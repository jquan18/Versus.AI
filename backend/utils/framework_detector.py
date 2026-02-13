"""
Framework Detector — Detect web framework and package manager from project files.

Hackathon scope: Next.js + Vite + static HTML. Others get explicit error.
"""
import json
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class FrameworkInfo:
    """Detected framework information."""
    name: str                    # nextjs, vite, static, unknown
    build_command: Optional[str]  # e.g., "npm run build"
    start_command: Optional[str]  # e.g., "npm run start"
    output_dir: Optional[str]     # e.g., ".next", "dist"
    supported: bool = True


@dataclass
class PackageManagerInfo:
    """Detected package manager."""
    name: str       # npm, pnpm, yarn, bun
    install_cmd: str  # e.g., "pnpm install"
    run_cmd: str      # e.g., "pnpm run"


# Lock file → package manager mapping
LOCKFILE_MAP = {
    "pnpm-lock.yaml": PackageManagerInfo("pnpm", "pnpm install", "pnpm run"),
    "yarn.lock": PackageManagerInfo("yarn", "yarn install", "yarn"),
    "bun.lockb": PackageManagerInfo("bun", "bun install", "bun run"),
    "package-lock.json": PackageManagerInfo("npm", "npm install", "npm run"),
}


class FrameworkDetector:
    """Detect web framework and package manager from project files."""

    def detect_framework(self, work_dir: Path) -> FrameworkInfo:
        """Detect framework by checking package.json and config files.

        Args:
            work_dir: Root directory of the cloned project.

        Returns:
            FrameworkInfo with build/serve commands.
        """
        pkg_json = work_dir / "package.json"

        # Check for Next.js
        if self._has_next_config(work_dir):
            return FrameworkInfo(
                name="nextjs",
                build_command="build",
                start_command="start",
                output_dir=".next",
            )

        # Check for Vite
        if self._has_vite_config(work_dir):
            return FrameworkInfo(
                name="vite",
                build_command="build",
                start_command=None,  # Serve dist with npx serve
                output_dir="dist",
            )

        # Check package.json for framework clues
        if pkg_json.exists():
            try:
                data = json.loads(pkg_json.read_text())
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}

                if "next" in deps:
                    return FrameworkInfo(
                        name="nextjs",
                        build_command="build",
                        start_command="start",
                        output_dir=".next",
                    )
                if "vite" in deps:
                    return FrameworkInfo(
                        name="vite",
                        build_command="build",
                        start_command=None,
                        output_dir="dist",
                    )

                # Generic Node.js project with build/start scripts
                scripts = data.get("scripts", {})
                if "build" in scripts and "start" in scripts:
                    return FrameworkInfo(
                        name="node",
                        build_command="build",
                        start_command="start",
                        output_dir=None,
                    )

            except Exception as e:
                logger.warning(f"Failed to parse package.json: {e}")

        # Static HTML site
        if (work_dir / "index.html").exists():
            return FrameworkInfo(
                name="static",
                build_command=None,
                start_command=None,
                output_dir=".",
            )

        # Unsupported
        return FrameworkInfo(
            name="unknown",
            build_command=None,
            start_command=None,
            output_dir=None,
            supported=False,
        )

    def detect_package_manager(self, work_dir: Path) -> PackageManagerInfo:
        """Detect package manager from lockfile or packageManager field.

        Priority:
        1. Lockfile presence (most reliable)
        2. packageManager field in package.json
        3. Fallback to npm

        Args:
            work_dir: Root directory of the cloned project.

        Returns:
            PackageManagerInfo with install/run commands.
        """
        # Check lockfiles (in order of preference)
        for lockfile, pm_info in LOCKFILE_MAP.items():
            if (work_dir / lockfile).exists():
                logger.info(f"Detected {pm_info.name} from {lockfile}")
                return pm_info

        # Check packageManager field in package.json
        pkg_json = work_dir / "package.json"
        if pkg_json.exists():
            try:
                data = json.loads(pkg_json.read_text())
                pm_field = data.get("packageManager", "")
                if pm_field.startswith("pnpm"):
                    return LOCKFILE_MAP["pnpm-lock.yaml"]
                elif pm_field.startswith("yarn"):
                    return LOCKFILE_MAP["yarn.lock"]
                elif pm_field.startswith("bun"):
                    return LOCKFILE_MAP["bun.lockb"]
            except Exception:
                pass

        # Default to npm
        return LOCKFILE_MAP["package-lock.json"]

    def _has_next_config(self, work_dir: Path) -> bool:
        """Check for Next.js config files."""
        for name in ["next.config.js", "next.config.mjs", "next.config.ts"]:
            if (work_dir / name).exists():
                return True
        return False

    def _has_vite_config(self, work_dir: Path) -> bool:
        """Check for Vite config files."""
        for name in ["vite.config.js", "vite.config.ts", "vite.config.mjs"]:
            if (work_dir / name).exists():
                return True
        return False
