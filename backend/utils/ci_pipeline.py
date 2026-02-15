"""
CI Pipeline — Clone → Detect → Build → Serve → Test → Cleanup.

The core CI/CD engine that:
1. Checks for preview deployments (Vercel/Netlify) first
2. Falls back to local build if no preview URL
3. Runs persona agents against the served app
4. Posts results to GitHub and dashboard
"""
import asyncio
import logging
import os
import shutil
import signal
import stat
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlparse, urlunparse
from typing import Optional, Dict, Any

import httpx

from backend.config import get_settings
from backend.supabase_client import supabase
from backend.utils.framework_detector import FrameworkDetector
from backend.utils.port_manager import PortManager
from backend.utils.github_repo import normalize_github_repo, github_https_clone_url, safe_workdir_slug

logger = logging.getLogger(__name__)


class CIPipeline:
    """Clone → Detect → Build → Serve → Test → Cleanup pipeline."""

    def __init__(self, notifier=None):
        settings = get_settings()
        self._build_timeout = settings.CI_BUILD_TIMEOUT
        self._build_semaphore = asyncio.Semaphore(settings.CI_MAX_CONCURRENT_BUILDS)
        self._work_base = Path(settings.CI_WORK_DIR) if settings.CI_WORK_DIR else Path(tempfile.gettempdir()) / "versus_ci"
        self._work_base.mkdir(parents=True, exist_ok=True)
        self._detector = FrameworkDetector()
        self._notifier = notifier

    async def run(self, ci_run_id: str, project: dict, github_sha: str) -> Optional[Dict[str, Any]]:
        """Execute the full CI pipeline.

        Args:
            ci_run_id: CI run UUID from Supabase.
            project: Project dict from Supabase.
            github_sha: Git SHA or ref to build.

        Returns:
            Test results dict, or None on failure.
        """
        self._update_status(ci_run_id, "cloning")
        build_log_parts = []
        work_dir = None
        server_process = None
        port = None

        try:
            # Strategy 1: Check for preview deployment
            preview_url = await self._check_preview_deployment(project, github_sha)
            if preview_url:
                build_log_parts.append(f"Found preview deployment: {preview_url}")
                self._update_status(ci_run_id, "testing", "\n".join(build_log_parts))
                test_url = f"{preview_url}{project.get('target_path', '/')}"
                results = await self._run_test(project, test_url, ci_run_id)
                await self._finalize(ci_run_id, project, results, "\n".join(build_log_parts))
                return results

            # Strategy 2: Local build
            async with self._build_semaphore:
                # 1. Clone
                work_dir = await self._clone_repo(project["github_repo"], github_sha)
                build_log_parts.append(f"Cloned {project['github_repo']}@{github_sha[:8]}")

                # 2. Detect framework
                framework = self._detector.detect_framework(work_dir)
                pkg_manager = self._detector.detect_package_manager(work_dir)
                build_log_parts.append(f"Framework: {framework.name}, PM: {pkg_manager.name}")

                if not framework.supported:
                    error_msg = (
                        f"Unsupported framework '{framework.name}'. "
                        f"Currently supports Next.js and Vite."
                    )
                    build_log_parts.append(f"ERROR: {error_msg}")
                    self._update_status(ci_run_id, "failed", "\n".join(build_log_parts), error_msg)
                    return None

                self._update_status(ci_run_id, "building", "\n".join(build_log_parts))

                # 3. Install dependencies
                install_log = await self._run_command(
                    pkg_manager.install_cmd, work_dir, timeout=120
                )
                build_log_parts.append(f"Install: {install_log[:500]}")

                # 4. Build (with timeout)
                if framework.build_command:
                    build_cmd = project.get("build_command") or f"{pkg_manager.run_cmd} {framework.build_command}"
                    try:
                        build_output = await asyncio.wait_for(
                            self._run_command(build_cmd, work_dir),
                            timeout=self._build_timeout,
                        )
                        build_log_parts.append(f"Build: {build_output[:500]}")
                    except asyncio.TimeoutError:
                        error_msg = f"Build timed out after {self._build_timeout}s"
                        build_log_parts.append(f"ERROR: {error_msg}")
                        self._update_status(ci_run_id, "failed", "\n".join(build_log_parts), error_msg)
                        return None

                # 5. Serve on localhost
                port = await PortManager.acquire()
                self._update_status(ci_run_id, "serving", "\n".join(build_log_parts))

                server_process = await self._serve(work_dir, framework, port, project, pkg_manager)
                build_log_parts.append(f"Serving on localhost:{port}")

                # 6. Wait for server ready
                ready = await self._wait_for_ready(port, timeout=60)
                if not ready:
                    error_msg = f"Server failed to start on port {port}"
                    build_log_parts.append(f"ERROR: {error_msg}")
                    self._update_status(ci_run_id, "failed", "\n".join(build_log_parts), error_msg)
                    return None

                # 7. Run test
                self._update_status(ci_run_id, "testing", "\n".join(build_log_parts))
                test_url = f"http://localhost:{port}{project.get('target_path', '/')}"
                build_log_parts.append(f"Testing URL: {test_url}")
                results = await self._run_test(project, test_url, ci_run_id)

            # 8. Post results
            await self._finalize(ci_run_id, project, results, "\n".join(build_log_parts))
            return results

        except Exception as e:
            error_msg = str(e)[:500]
            build_log_parts.append(f"FATAL: {error_msg}")
            self._update_status(ci_run_id, "failed", "\n".join(build_log_parts), error_msg)
            logger.error(f"CI pipeline error: {e}", exc_info=True)
            # Send error alert
            if self._notifier:
                try:
                    await self._notifier.send_error_alert(
                        context="CI Pipeline",
                        error_message=error_msg,
                    )
                except Exception:
                    pass
            return None

        finally:
            # Guaranteed cleanup
            if server_process:
                self._kill_process(server_process)
            if port:
                await PortManager.release(port)
            if work_dir and work_dir.exists():
                try:
                    self._force_rmtree(work_dir)
                except Exception:
                    logger.debug(f"Failed to clean up {work_dir}")

    async def run_on_branch(
        self,
        repo_url: str,
        branch: str,
        original_issue: str,
    ) -> Dict[str, Any]:
        """Run a quick regression test on a fix branch.

        Clones the branch, builds, serves, and runs 1 persona against it
        to check whether the original issue is resolved and no new regressions
        were introduced.

        Args:
            repo_url: GitHub clone URL (e.g. "owner/repo" or full HTTPS URL).
            branch: Branch name to test (e.g. "fix/ISSUE-abc123").
            original_issue: Description of the original issue being fixed.

        Returns:
            Dict with keys: passed, new_issues, original_resolved, details.
        """
        REGRESSION_TIMEOUT = 300  # 5 minutes total

        try:
            result = await asyncio.wait_for(
                self._run_on_branch_inner(repo_url, branch, original_issue),
                timeout=REGRESSION_TIMEOUT,
            )
            return result
        except asyncio.TimeoutError:
            logger.error("Regression test timed out after %ds", REGRESSION_TIMEOUT)
            return {
                "passed": False,
                "new_issues": [],
                "original_resolved": False,
                "details": f"Regression test timed out after {REGRESSION_TIMEOUT}s",
            }
        except Exception as e:
            logger.error("Regression test failed: %s", e, exc_info=True)
            return {
                "passed": False,
                "new_issues": [],
                "original_resolved": False,
                "details": f"Regression error: {e}",
            }

    async def _run_on_branch_inner(
        self,
        repo_url: str,
        branch: str,
        original_issue: str,
    ) -> Dict[str, Any]:
        """Inner implementation for run_on_branch (called within timeout)."""
        work_dir = None
        server_process = None
        port = None

        try:
            # 1. Clone the branch
            from backend.utils.github_repo import normalize_github_repo
            repo_name = normalize_github_repo(repo_url)
            work_dir = await self._clone_repo(repo_name, branch)

            # 2. Detect framework and package manager
            framework = self._detector.detect_framework(work_dir)
            pkg_manager = self._detector.detect_package_manager(work_dir)

            if not framework.supported:
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": f"Unsupported framework: {framework.name}",
                }

            # 3. Install dependencies
            await self._run_command(pkg_manager.install_cmd, work_dir, timeout=120)

            # 4. Build
            if framework.build_command:
                build_cmd = f"{pkg_manager.run_cmd} {framework.build_command}"
                await self._run_command(build_cmd, work_dir, timeout=self._build_timeout)

            # 5. Serve on a free port
            port = await PortManager.acquire()
            # Build a minimal project dict for _serve
            project_stub = {"start_command": None, "target_path": "/"}
            server_process = await self._serve(work_dir, framework, port, project_stub, pkg_manager)

            # 6. Wait for server ready
            ready = await self._wait_for_ready(port, timeout=60)
            if not ready:
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": f"Server failed to start on port {port}",
                }

            # 7. Run a quick 1-persona smoke test
            test_url = f"http://localhost:{port}/"
            smoke_result = await self._run_regression_smoke_test(
                test_url, original_issue
            )

            return smoke_result

        finally:
            # Guaranteed cleanup
            if server_process:
                self._kill_process(server_process)
            if port:
                await PortManager.release(port)
            if work_dir and work_dir.exists():
                try:
                    self._force_rmtree(work_dir)
                except Exception:
                    logger.debug("Failed to clean up regression work dir %s", work_dir)

    async def _run_regression_smoke_test(
        self, test_url: str, original_issue: str
    ) -> Dict[str, Any]:
        """Run a single persona against the test URL for regression checking."""
        try:
            from backend import services as svc
            from backend.models.test_config import TestConfig

            orchestrator = svc.orchestrator
            if not orchestrator:
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": "TestOrchestrator not initialized",
                }

            # Use 1 persona for quick smoke test
            config = TestConfig(
                deriv_url=test_url,
                competitor_url=test_url,  # self-compare for regression
                network_profile="4G",
                device_profile="Mobile",
                enabled_persona_ids=["margaret_67_retiree"],
            )

            persona_repo = svc.persona_repository
            if not persona_repo:
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": "PersonaRepository not initialized",
                }

            all_personas = persona_repo.list_personas(enabled_only=False)
            personas = [p for p in all_personas if p.id == "margaret_67_retiree"]
            if not personas:
                # Fallback: use any single enabled persona
                enabled = persona_repo.list_personas(enabled_only=True)
                personas = enabled[:1] if enabled else []
            if not personas:
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": "No personas available for regression test",
                }

            test_id = await orchestrator.start_test(config, personas)

            # Wait for completion (max 3 minutes for single-persona smoke test)
            for _ in range(180):
                test_record = orchestrator.get_test_status(test_id)
                if test_record and test_record.get("status") in (
                    "completed", "failed", "stopped"
                ):
                    break
                await asyncio.sleep(1)
            else:
                # Timed out — stop the test
                await orchestrator.stop_test(test_id)
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": "Regression smoke test timed out after 3 minutes",
                }

            test_record = orchestrator.get_test_status(test_id)
            if not test_record:
                return {
                    "passed": False,
                    "new_issues": [],
                    "original_resolved": False,
                    "details": "Test record not found after completion",
                }

            # Analyze results
            agent_results = test_record.get("agent_results", [])
            root_causes = test_record.get("root_causes", [])

            # Check for new issues
            new_issues = []
            for rc in root_causes:
                rc_dict = rc if isinstance(rc, dict) else rc.model_dump()
                new_issues.append(rc_dict.get("root_cause", str(rc_dict)))

            # Check completion rate to determine if original issue persists
            completion_rate = test_record.get("deriv_completion_rate")
            # If persona completed the flow successfully (high completion),
            # the original issue is likely resolved
            original_resolved = (
                completion_rate is not None and completion_rate >= 0.8
            )

            # Passed = no new issues AND original issue appears resolved
            passed = len(new_issues) == 0 and original_resolved

            details_parts = [
                f"Completion rate: {completion_rate}",
                f"New issues found: {len(new_issues)}",
                f"Original resolved: {original_resolved}",
            ]

            return {
                "passed": passed,
                "new_issues": new_issues,
                "original_resolved": original_resolved,
                "details": "; ".join(details_parts),
            }

        except Exception as e:
            logger.error("Regression smoke test error: %s", e, exc_info=True)
            return {
                "passed": False,
                "new_issues": [],
                "original_resolved": False,
                "details": f"Smoke test error: {e}",
            }

    async def _check_preview_deployment(self, project: dict, sha: str) -> Optional[str]:
        """Check GitHub Deployments API for Vercel/Netlify preview URL."""
        try:
            repo_raw = project.get("github_repo", "")
            repo_full_name = normalize_github_repo(repo_raw)
            if not repo_full_name or "/" not in repo_full_name:
                return None

            user_id = project.get("user_id")
            if not user_id:
                return None

            user = supabase.table("users").select("github_access_token").eq("id", user_id).execute()
            if not user.data or not user.data[0].get("github_access_token"):
                return None

            token = user.data[0]["github_access_token"]

            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"https://api.github.com/repos/{repo_full_name}/deployments",
                    params={"sha": sha, "per_page": 5},
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                    timeout=10,
                )
                if resp.status_code != 200:
                    return None

                deployments = resp.json()
                for dep in deployments:
                    # Get deployment status (which contains the URL)
                    statuses_resp = await client.get(
                        dep["statuses_url"],
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Accept": "application/vnd.github.v3+json",
                        },
                        timeout=10,
                    )
                    if statuses_resp.status_code == 200:
                        statuses = statuses_resp.json()
                        for s in statuses:
                            if s.get("state") == "success" and s.get("environment_url"):
                                return s["environment_url"]

        except Exception as e:
            logger.debug(f"Preview deployment check failed: {e}")

        return None

    @staticmethod
    def _force_rmtree(path: Path):
        """Remove directory tree, handling Windows read-only files (e.g. .git)."""
        def _on_error(func, fpath, exc_info):
            # Clear read-only flag and retry
            try:
                os.chmod(fpath, stat.S_IWRITE)
                func(fpath)
            except Exception:
                pass
        shutil.rmtree(path, onerror=_on_error)

    async def _clone_repo(self, repo: str, sha: str) -> Path:
        """Shallow clone the repository."""
        # Use UUID to guarantee unique dir (avoids stale leftovers from prior runs)
        run_id = uuid.uuid4().hex[:8]

        repo_full_name = normalize_github_repo(repo)
        # Windows-safe, short workdir name (avoid ':', '?', etc.)
        slug = safe_workdir_slug(repo_full_name)
        work_dir = self._work_base / f"{slug}_{run_id}"
        if work_dir.exists():
            self._force_rmtree(work_dir)

        # Clone with depth=1 for speed; include token for private repo access
        settings = get_settings()
        clone_url = github_https_clone_url(repo_full_name, token=settings.GITHUB_TOKEN)
        # If sha is a branch name (not 40-char hex), clone that branch
        if len(sha) < 40:
            clone_cmd = f"git clone --depth 1 --branch {sha} {clone_url} \"{work_dir}\""
        else:
            clone_cmd = f"git clone --depth 1 {clone_url} \"{work_dir}\""

        try:
            clone_output = await self._run_command(clone_cmd, self._work_base, timeout=120)
        except RuntimeError as e:
            # If branch not found, try the other common default (main <-> master)
            err_msg = str(e)
            if len(sha) < 40 and "not found" in err_msg:
                fallback = "master" if sha == "main" else "main" if sha == "master" else None
                if fallback:
                    logger.warning(
                        f"Branch '{sha}' not found, retrying with '{fallback}'"
                    )
                    if work_dir.exists():
                        self._force_rmtree(work_dir)
                    fallback_cmd = f"git clone --depth 1 --branch {fallback} {clone_url} \"{work_dir}\""
                    clone_output = await self._run_command(fallback_cmd, self._work_base, timeout=120)
                else:
                    raise
            else:
                raise

        # If SHA is a full commit hash, fetch and checkout
        if len(sha) == 40:
            await self._run_command(f"git fetch origin {sha}", work_dir, timeout=60)
            await self._run_command(f"git checkout {sha}", work_dir, timeout=10)

        # Verify clone worked — raise if package.json missing
        if not (work_dir / "package.json").exists() and not (work_dir / "index.html").exists():
            contents = list(work_dir.iterdir()) if work_dir.exists() else []
            raise RuntimeError(
                f"Clone failed — no package.json or index.html found. "
                f"Dir contents: {[f.name for f in contents[:20]]}. "
                f"Git output: {clone_output[:300]}"
            )

        return work_dir

    async def _serve(self, work_dir: Path, framework, port: int, project: dict, pkg_manager) -> asyncio.subprocess.Process:
        """Start a local dev server."""
        start_cmd = project.get("start_command")

        if start_cmd:
            cmd = start_cmd
        elif framework.name == "nextjs":
            cmd = f"{pkg_manager.run_cmd} start -- -p {port}"
        elif framework.name == "vite":
            cmd = f"npx serve {framework.output_dir or 'dist'} -l {port}"
        elif framework.name == "static":
            cmd = f"npx serve . -l {port}"
        else:
            cmd = f"{pkg_manager.run_cmd} start"

        env = os.environ.copy()
        env["PORT"] = str(port)

        if sys.platform == "win32":
            process = await asyncio.create_subprocess_shell(
                cmd,
                cwd=str(work_dir),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        else:
            process = await asyncio.create_subprocess_shell(
                cmd,
                cwd=str(work_dir),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                preexec_fn=os.setsid,
            )

        logger.info(f"Server started: PID={process.pid}, port={port}, cmd={cmd}")
        return process

    async def _wait_for_ready(self, port: int, timeout: int = 60) -> bool:
        """Wait for the server to respond on the given port."""
        import time
        start = time.time()
        async with httpx.AsyncClient() as client:
            while time.time() - start < timeout:
                try:
                    resp = await client.get(f"http://localhost:{port}/", timeout=3)
                    if resp.status_code < 500:
                        logger.info(f"Server ready on port {port} (took {time.time()-start:.1f}s)")
                        return True
                except Exception:
                    pass
                await asyncio.sleep(1)
        return False

    async def _run_test(self, project: dict, test_url: str, ci_run_id: str) -> Dict[str, Any]:
        """Run persona agents against the test URL.

        Uses the existing TestOrchestrator to run the actual test.
        """
        from backend import services as svc
        from backend.models.test_config import TestConfig, TestTarget

        orchestrator = svc.orchestrator
        if not orchestrator:
            raise RuntimeError("TestOrchestrator not initialized")

        # Build test config from project settings
        persona_ids = project.get("enabled_persona_ids")
        if persona_ids is None:
          # Backward compatible default (older projects without configuration)
          persona_ids = ["margaret_67_retiree"]

        raw_targets = project.get("targets") or []
        normalized_targets = []
        invalid_targets = []

        if raw_targets:
            for t in raw_targets:
                base_url = t.get("url", "")
                resolved_url = self._append_target_path_if_needed(
                    base_url, project.get("target_path", "/")
                )
                parsed = urlparse(resolved_url)
                if not parsed.scheme or not parsed.netloc:
                    invalid_targets.append(base_url or resolved_url)
                    continue
                normalized_targets.append(
                    {
                        **t,
                        "id": t.get("id") or str(uuid.uuid4())[:8],
                        "url": resolved_url,
                    }
                )

        if invalid_targets:
            logger.warning(
                "CI run %s: ignoring invalid target URLs: %s",
                ci_run_id,
                ", ".join(invalid_targets),
            )

        if normalized_targets:
            targets = normalized_targets
        else:
            # No external targets — construct from CI build URL + target paths
            target_paths = project.get("target_paths") or [project.get("target_path", "/")]
            targets = []
            for path in target_paths:
                # Ensure path starts with /
                if not path.startswith("/"):
                    path = "/" + path
                # Combine test_url base with path
                parsed_base = urlparse(test_url)
                full_url = f"{parsed_base.scheme}://{parsed_base.netloc}{path}"
                # Generate slug for ID (e.g. "/signin" -> "signin")
                slug = path.strip("/").replace("/", "_") or "root"
                targets.append(
                    TestTarget(
                        id=slug,
                        url=full_url,
                        name=path,
                    ).model_dump(mode="json")
                )

        logger.info(
            f"CI run {ci_run_id}: enabled_persona_ids={persona_ids} targets={len(targets)}"
        )

        # Resolve the project owner's user_id so the test_run is visible via RLS
        project_user_id = project.get("user_id")

        config = TestConfig(
            targets=[TestTarget(**t) if isinstance(t, dict) else t for t in targets],
            control_target_id=project.get("control_target_id"),
            network_profile="4G",
            device_profile="Mobile",
            enabled_persona_ids=persona_ids,
            ci_project_id=project.get("id"),  # Enable visual regression
            user_id=project_user_id,
        )

        # Load personas from repository
        persona_repo = svc.persona_repository
        if not persona_repo:
            raise RuntimeError("PersonaRepository not initialized")

        all_personas = persona_repo.list_personas(enabled_only=False)
        personas = [p for p in all_personas if p.id in persona_ids]
        if not personas:
            # Fallback: use all enabled personas
            personas = persona_repo.list_personas(enabled_only=True)
        if not personas:
            raise RuntimeError(f"No personas found for IDs: {persona_ids}")

        # Run the test (this is the same path as manual testing from dashboard)
        test_id = await orchestrator.start_test(config, personas)

        # Link CI run to test
        supabase.table("ci_runs").update({"test_id": test_id}).eq("id", ci_run_id).execute()

        # Wait for test completion (poll status)
        # Allow 20 minutes — agents on competitor sites with CAPTCHAs can be slow
        for _ in range(1200):  # Max 20 minutes
            test_record = orchestrator.get_test_status(test_id)
            if test_record and test_record.get("status") in ("completed", "failed", "stopped"):
                return test_record
            await asyncio.sleep(1)

        # Timed out — stop the test gracefully so agents clean up
        logger.warning(f"CI test {test_id} timed out after 20 minutes, stopping")
        if self._notifier:
            try:
                await self._notifier.send_error_alert(
                    context="CI Pipeline",
                    error_message=f"Test {test_id} timed out after 20 minutes",
                )
            except Exception:
                pass
        await orchestrator.stop_test(test_id)

        # Give it a moment to finalize after stop
        await asyncio.sleep(3)
        test_record = orchestrator.get_test_status(test_id)
        if test_record and test_record.get("agent_results"):
            return test_record

        return None  # Signal to _finalize that no results are available

    @staticmethod
    def _append_target_path_if_needed(base_url: str, target_path: str) -> str:
        """Append project target_path to competitor base URL if it has no path.

        If base_url already contains a non-root path, it is returned unchanged.
        """
        try:
            parsed = urlparse(base_url)
            # If it's not an absolute URL, leave it as-is and let TestConfig validate/fail
            if not parsed.scheme or not parsed.netloc:
                return base_url

            existing_path = parsed.path or ""
            if existing_path not in ("", "/"):
                return base_url

            path = target_path or "/"
            if not path.startswith("/"):
                path = "/" + path

            updated = parsed._replace(path=path)
            return urlunparse(updated)
        except Exception:
            return base_url

    async def _finalize(self, ci_run_id: str, project: dict, results: Optional[Dict], build_log: str):
        """Update CI run with results and post to GitHub."""
        if not results:
            self._update_status(ci_run_id, "failed", build_log, "No results returned")
            return

        # Determine final status — only "completed" if we actually have agent results
        result_status = results.get("status", "")
        has_results = bool(results.get("agent_results"))
        if result_status in ("completed", "stopped") and has_results:
            final_status = "completed"
        elif result_status == "stopped":
            final_status = "completed"  # Stopped with partial results is still valid
        else:
            final_status = "failed"

        update = {
            "status": final_status,
            "build_log": build_log[:10000],
            "completed_at": "now()",
        }

        if not has_results and result_status not in ("completed",):
            update["error_message"] = results.get("error", "Test did not produce results")[:500]

        if results.get("target_results") is not None:
            update["target_results"] = results.get("target_results", {})
        config_obj = results.get("config")
        if config_obj and getattr(config_obj, "control_target_id", None):
            update["control_target_id"] = getattr(config_obj, "control_target_id")
        if results.get("root_causes"):
            root_causes = results["root_causes"]
            update["root_causes"] = [
                rc.model_dump() if hasattr(rc, "model_dump") else rc
                for rc in root_causes
            ]
        if results.get("agent_results"):
            # Store lightweight version (no screenshots)
            update["agent_results"] = [
                {k: v for k, v in ar.items() if k != "thought_history"}
                for ar in results["agent_results"]
            ]

        supabase.table("ci_runs").update(update).eq("id", ci_run_id).execute()

        # Post results to GitHub PR if applicable
        try:
            ci_run = supabase.table("ci_runs").select("*").eq("id", ci_run_id).execute()
            if ci_run.data:
                run_data = ci_run.data[0]
                if run_data.get("github_pr_number"):
                    from backend.utils.github_ci_reporter import GitHubCIReporter
                    reporter = GitHubCIReporter()
                    await reporter.post_pr_comment(
                        project["github_repo"],
                        run_data["github_pr_number"],
                        results,
                        run_data.get("github_sha", ""),
                    )
        except Exception as e:
            logger.warning(f"GitHub reporting failed: {e}")

        # Send Telegram CI alert
        if self._notifier:
            try:
                ci_run = supabase.table("ci_runs").select("*").eq("id", ci_run_id).execute()
                run_data = ci_run.data[0] if ci_run.data else {}
                await self._notifier.send_ci_alert(
                    ci_run_id=ci_run_id,
                    project_name=project.get("name", project.get("github_repo", "")),
                    repo=project.get("github_repo", ""),
                    ref=run_data.get("github_ref", ""),
                    sha=run_data.get("github_sha", ""),
                    status=final_status,
                    target_results=results.get("target_results", {}),
                    root_causes=results.get("root_causes"),
                    pr_number=run_data.get("github_pr_number"),
                    error_message=results.get("error"),
                )
            except Exception as e:
                logger.warning(f"Telegram CI alert failed: {e}")

    def _update_status(self, ci_run_id: str, status: str, build_log: str = "", error: str = ""):
        """Update CI run status in Supabase."""
        update = {"status": status}
        if build_log:
            update["build_log"] = build_log[:10000]
        if error:
            update["error_message"] = error[:500]
        supabase.table("ci_runs").update(update).eq("id", ci_run_id).execute()

    def _kill_process(self, process: asyncio.subprocess.Process):
        """Kill a server process (Windows-safe)."""
        try:
            if sys.platform == "win32":
                os.system(f"taskkill /F /T /PID {process.pid}")
            else:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except Exception as e:
            logger.debug(f"Process cleanup error: {e}")

    async def _run_command(self, cmd: str, cwd: Path, timeout: int = 300) -> str:
        """Run a shell command and return stdout.

        Uses the ProactorEventLoop helper on Windows (patched by main.py)
        to avoid 'Future attached to a different loop' errors.
        """
        # Use safe helper if available (set by main.py on Windows SelectorEventLoop)
        _safe_run = getattr(sys.modules.get(__name__), '_run_subprocess_shell', None)
        if _safe_run is not None:
            stdout, _, returncode = await _safe_run(
                cmd,
                timeout=timeout,
                cwd=str(cwd),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            output = stdout.decode("utf-8", errors="replace") if stdout else ""
            if returncode != 0:
                logger.warning(f"Command failed (rc={returncode}): {cmd}\n{output[:500]}")
            return output

        # Standard path (ProactorEventLoop or non-Windows)
        process = await asyncio.create_subprocess_shell(
            cmd,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout)
        output = stdout.decode("utf-8", errors="replace") if stdout else ""
        if process.returncode != 0:
            logger.warning(f"Command failed (rc={process.returncode}): {cmd}\n{output[:500]}")
        return output
