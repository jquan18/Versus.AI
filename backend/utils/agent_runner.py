"""
PersonaAgent - Wrapper around browser-use Agent with persona-specific behavior.

Handles:
- Persona system prompt injection
- Real-time streaming via WebSocket
- Metric tracking (frustration, impatience, alarm_level)
- Screenshot capture and thought extraction
- Quit threshold enforcement
- Screen recording for bug reproduction
- Actual browser action tracking for reproduction steps
"""
import base64
import io
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable, Dict, Any, List
from browser_use import Agent, Browser

from backend.models import Persona, AgentUpdate, AgentThoughtEntry
from backend.utils.persona_prompt_builder import PersonaPromptBuilder
from backend.utils.network_profiles import NetworkProfile

# Directory for storing recordings
RECORDINGS_DIR = Path(__file__).parent.parent / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)


class PersonaAgent:
    """
    Wrapper around browser-use Agent with persona-specific behavior.

    Manages a single persona testing a single site with real-time streaming.
    """

    def __init__(
        self,
        persona: Persona,
        site_url: str,
        llm,  # LangChain LLM instance
        websocket_callback: Optional[Callable] = None,
        browser_session: Optional[Browser] = None,
        network_profile: Optional[NetworkProfile] = None,
        enable_recording: bool = True,
        test_id: Optional[str] = None
    ):
        """
        Initialize PersonaAgent.

        Args:
            persona: Persona configuration
            site_url: Target site URL to test
            llm: LangChain LLM instance (ChatGoogle, ChatOpenAI, etc)
            websocket_callback: Async function to broadcast updates
            browser_session: Shared Browser instance (if None, agent creates its own)
            network_profile: Network throttling profile to apply
            enable_recording: Whether to enable screen recording for bug reproduction
            test_id: Test run identifier for organizing recordings
        """
        self.persona = persona
        self.site_url = site_url
        self.llm = llm
        self.websocket_callback = websocket_callback
        self.browser_session = browser_session
        self.network_profile = network_profile
        self.enable_recording = enable_recording
        self.test_id = test_id or datetime.utcnow().strftime("%Y%m%d_%H%M%S")

        # Tracking state
        self.current_metric_value = 0  # Starts at 0, increases with frustration
        self.step_count = 0
        self.issues_detected = []
        self.should_quit = False
        self._throttling_applied = False
        self.thought_history: list[AgentThoughtEntry] = []

        # NEW: Track actual browser actions for reproduction steps
        self.action_history: List[Dict[str, Any]] = []
        self.video_path: Optional[str] = None
        self._recording_dir: Optional[Path] = None

        # Build persona-specific system prompt
        prompt_builder = PersonaPromptBuilder()
        self.system_prompt = prompt_builder.build_prompt(persona)

        # Task description for the agent
        self.task = self._build_task_description()

        # Logger
        self.logger = logging.getLogger(f"{__name__}.{persona.name}")

    def _build_task_description(self) -> str:
        """
        Build task description for browser-use Agent.

        Returns:
            Task string with persona context and goal
        """
        return f"""
You are {self.persona.name}, a {self.persona.age}-year-old user testing the signup flow at {self.site_url}.

Your goal: Complete the signup process while staying in character as someone with these traits:
{self.persona.traits}

Your triggers (things that frustrate you):
{', '.join(self.persona.triggers)}

Start by navigating to {self.site_url} and attempt to complete the signup flow.
Think out loud about your experience and report any issues you encounter.

CRITICAL BROWSER INTERACTION RULES:
1. NEVER use the 'dropdown_options' action. Most modern websites use custom dropdown components
   (divs, buttons, spans) that are NOT standard HTML <select> elements. Instead:
   - Click the dropdown element to open it
   - Wait briefly for options to appear
   - Then click the desired option directly
   - If you can't find dropdown options, try using 'find_elements' to locate them
2. If a website blocks you (Cloudflare, CAPTCHA, security block), do NOT waste steps trying
   to bypass it. Immediately call 'done' with success=False and explain the block.
3. Do NOT search on external search engines for alternative links. If the target URL is blocked,
   report it as a finding and finish.
4. Do NOT attempt to solve CAPTCHAs. Report them as an accessibility/usability issue and finish.
5. Use 'click' actions to interact with form elements. If an element doesn't respond,
   try 'evaluate' with JavaScript to click it directly.
"""

    async def _on_step_end(self, agent: Agent):
        """
        Hook called after each browser action.

        Captures state, takes screenshot, extracts thought, and streams update.
        """
        self.step_count += 1

        # Apply network throttling on first step (browser is now started)
        if not self._throttling_applied and self.network_profile and self.browser_session:
            self._throttling_applied = True
            await self._apply_network_throttling(agent)

        # Get browser state (includes screenshot)
        state = None
        current_url = self.site_url
        try:
            state = await agent.browser_session.get_browser_state_summary(include_screenshot=True)
            if state:
                current_url = state.url or self.site_url
        except Exception as e:
            self.logger.warning(f"Failed to get browser state: {e}")

        # Extract thought from agent's last reasoning
        thought = "Processing..."
        evaluation = ""
        memory = ""
        next_goal = ""
        action_text = ""
        if agent.history and agent.history.model_thoughts():
            thoughts = agent.history.model_thoughts()
            if thoughts:
                last_thought = thoughts[-1]
                # Extract thinking field from AgentBrain object
                if hasattr(last_thought, 'thinking'):
                    thought = last_thought.thinking or ""
                if hasattr(last_thought, 'evaluation'):
                    evaluation = last_thought.evaluation or ""
                elif hasattr(last_thought, 'eval'):
                    evaluation = last_thought.eval or ""
                if hasattr(last_thought, 'memory'):
                    memory = last_thought.memory or ""
                if hasattr(last_thought, 'next_goal'):
                    next_goal = last_thought.next_goal or ""
                    if not thought:
                        thought = next_goal

        # Extract last action text
        if agent.history and agent.history.model_actions():
            actions = agent.history.model_actions()
            if actions:
                last_actions = actions[-1]
                if last_actions:
                    try:
                        action_text = str(last_actions[0]) if last_actions else ""
                    except Exception:
                        action_text = ""

        # NEW: Track this action for reproduction steps
        if action_text:
            self.action_history.append({
                "step": self.step_count,
                "action": action_text,
                "url": current_url,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "thought": thought if thought else ""
            })

        # Take screenshot
        screenshot_b64 = None
        try:
            # Method 1: Use screenshot from browser state summary (already captured above)
            if state and state.screenshot:
                ss = state.screenshot
                # state.screenshot is already base64 string from browser-use
                if ss.startswith("data:image"):
                    screenshot_b64 = ss
                else:
                    screenshot_b64 = f"data:image/png;base64,{ss}"
                self.logger.info(f"Step {self.step_count}: Screenshot from state summary ({len(ss)} chars)")
        except Exception as e:
            self.logger.warning(f"Step {self.step_count}: Failed to get screenshot from state: {e}")

        if not screenshot_b64:
            try:
                # Method 2: Direct take_screenshot call as fallback
                if agent.browser_session:
                    raw_bytes = await agent.browser_session.take_screenshot()
                    if raw_bytes:
                        b64_str = base64.b64encode(raw_bytes).decode('utf-8')
                        screenshot_b64 = f"data:image/png;base64,{b64_str}"
                        self.logger.info(f"Step {self.step_count}: Screenshot from take_screenshot ({len(b64_str)} chars)")
                    else:
                        self.logger.warning(f"Step {self.step_count}: take_screenshot returned empty bytes")
                else:
                    self.logger.warning(f"Step {self.step_count}: No browser_session available for screenshot")
            except Exception as e:
                self.logger.error(f"Step {self.step_count}: Screenshot fallback error: {e}", exc_info=True)

        # Resize screenshot to reduce WebSocket payload size (max ~800px wide)
        if screenshot_b64:
            screenshot_b64 = self._resize_screenshot(screenshot_b64)

        if not screenshot_b64:
            self.logger.warning(f"Step {self.step_count}: No screenshot captured for {self.persona.name} on {self.site_url}")

        # Update metric value based on triggers
        thought = thought if thought else ""
        issue_detected = self._check_triggers(thought, current_url)
        if issue_detected:
            self.current_metric_value = min(10, self.current_metric_value + 1)
            self.issues_detected.append(issue_detected)

        # Check quit threshold
        if self.current_metric_value >= self.persona.quit_threshold:
            self.should_quit = True
            agent.pause()

        # Accumulate thought history entry (with screenshot)
        thought_entry = AgentThoughtEntry(
            step_number=self.step_count,
            timestamp=datetime.utcnow().isoformat() + "Z",
            current_url=current_url,
            thought=thought or "",
            evaluation=evaluation,
            memory=memory,
            next_goal=next_goal,
            action=action_text,
            metric_value=self.current_metric_value,
            issue_detected=issue_detected,
            screenshot=screenshot_b64
        )
        self.thought_history.append(thought_entry)

        # Stream update via WebSocket
        if self.websocket_callback:
            # Strip screenshots from thought_history to keep WebSocket payload small.
            # The current step's screenshot is sent in AgentUpdate.screenshot;
            # the frontend accumulates per-step screenshots locally.
            lightweight_history = []
            for e in self.thought_history:
                entry_dict = e.model_dump()
                entry_dict["screenshot"] = ""  # strip heavy data
                lightweight_history.append(entry_dict)

            update = AgentUpdate(
                persona=self.persona.name,
                site=self.site_url,
                timestamp=datetime.utcnow().isoformat() + "Z",
                current_url=current_url,
                screenshot=screenshot_b64,
                thought=thought or "",
                metric_value=self.current_metric_value,
                metric_name=self.persona.metric_name,
                issue_detected=issue_detected,
                step_number=self.step_count,
                thought_history=lightweight_history
            )
            await self.websocket_callback(update.model_dump())

    def _resize_screenshot(self, screenshot_b64: str, max_width: int = 800) -> str:
        """
        Resize a base64 screenshot to reduce payload size for WebSocket.

        Args:
            screenshot_b64: Base64-encoded screenshot with data URI prefix
            max_width: Maximum width in pixels

        Returns:
            Resized base64-encoded screenshot
        """
        try:
            from PIL import Image

            # Strip data URI prefix
            if ";base64," in screenshot_b64:
                header, b64_data = screenshot_b64.split(";base64,", 1)
            else:
                return screenshot_b64

            # Decode
            raw_bytes = base64.b64decode(b64_data)
            img = Image.open(io.BytesIO(raw_bytes))

            # Only resize if wider than max_width
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.LANCZOS)

            # Re-encode as JPEG for smaller size
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=70)
            b64_str = base64.b64encode(buffer.getvalue()).decode('utf-8')
            return f"data:image/jpeg;base64,{b64_str}"
        except ImportError:
            self.logger.debug("Pillow not installed, sending full-size screenshot")
            return screenshot_b64
        except Exception as e:
            self.logger.warning(f"Screenshot resize failed: {e}")
            return screenshot_b64

    def _check_triggers(self, thought, current_url):
        """
        Check if any persona triggers are present in current state.

        Args:
            thought: Agent's current thought/reasoning
            current_url: Current page URL

        Returns:
            Issue description if trigger detected, None otherwise
        """
        # Guard against None thought (LLM error / no response)
        if not thought:
            return None
        thought_lower = thought.lower()

        for trigger in self.persona.triggers:
            trigger_lower = trigger.lower()

            # Simple keyword matching
            if trigger_lower in thought_lower:
                return f"Detected: {trigger}"

            # URL-based checks
            if "non-https" in trigger_lower and not current_url.startswith("https://"):
                return "Non-HTTPS connection detected"

        return None

    async def run(self) -> Dict[str, Any]:
        """
        Run the persona agent through the signup flow.

        Returns:
            Dict with execution results (completion status, metrics, issues, 
            reproduction_steps, and video_path if issues were found)
        """
        # Create browser-use Agent with persona prompt and its own browser
        agent = Agent(
            task=self.task,
            llm=self.llm,
            extend_system_message=self.system_prompt,
            use_vision=True,  # Enable vision for screenshot analysis
            browser_session=self.browser_session  # Each agent has its own browser
        )

        # Run agent with lifecycle hook
        # Network throttling is applied inside _on_step_end on first step
        # (after browser is started and CDP session is available)

        # Run agent with lifecycle hook
        try:
            history = await agent.run(
                on_step_end=self._on_step_end,
                max_steps=self.persona.browser_config.max_steps
            )

            # Determine completion status
            completed = not self.should_quit
            final_result = history.final_result() if history else "Unknown"

            # Extract actual reproduction steps from browser history
            reproduction_steps = self._extract_reproduction_steps()

            # Handle video recording based on issues detected
            video_path = await self._handle_video_recording(has_issues=len(self.issues_detected) > 0)

            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "completed": completed,
                "quit_reason": "Exceeded quit threshold" if self.should_quit else None,
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "final_result": final_result,
                "thought_history": [e.model_dump() for e in self.thought_history],
                "reproduction_steps": reproduction_steps,  # NEW: Actual browser actions
                "action_history": self.action_history,     # NEW: Full action log
                "video_path": video_path                   # NEW: Video if issues found
            }

        except Exception as e:
            self.logger.error(f"Agent error for {self.persona.name} on {self.site_url}: {e}", exc_info=True)
            
            # For errors, always try to save video for debugging
            video_path = await self._handle_video_recording(has_issues=True)
            reproduction_steps = self._extract_reproduction_steps()
            
            return {
                "persona": self.persona.name,
                "site": self.site_url,
                "completed": False,
                "error": str(e),
                "steps_taken": self.step_count,
                "final_metric_value": self.current_metric_value,
                "issues_detected": self.issues_detected,
                "thought_history": [e.model_dump() for e in self.thought_history],
                "reproduction_steps": reproduction_steps,
                "action_history": self.action_history,
                "video_path": video_path
            }

        # NOTE: No finally block with browser cleanup
        # Browser is managed by test orchestrator when using shared browser

    async def _apply_network_throttling(self, agent: Agent):
        """
        Apply network throttling via CDP before agent navigation.

        Args:
            agent: browser-use Agent instance
        """
        from backend.utils.network_profiles import apply_network_throttling_cdp

        if not self.network_profile or not self.browser_session:
            return

        self.logger.info(f"Applying network profile: {self.network_profile.value}")
        success = await apply_network_throttling_cdp(
            self.browser_session,
            self.network_profile
        )

        if not success:
            self.logger.warning("Throttling failed - continuing at full speed")

    def _extract_reproduction_steps(self) -> List[str]:
        """
        Extract human-readable reproduction steps from actual browser action history.
        
        Unlike AI-generated guesses, these are the REAL actions taken by the agent.
        
        Returns:
            List of human-readable steps for bug reproduction
        """
        if not self.action_history:
            return ["No actions recorded"]
        
        steps = []
        prev_url = None
        
        for action_entry in self.action_history:
            action = action_entry.get("action", "")
            url = action_entry.get("url", "")
            
            # Handle URL navigation
            if url != prev_url:
                if prev_url is None:
                    steps.append(f"Navigate to {url}")
                else:
                    steps.append(f"Page changed to {url}")
                prev_url = url
            
            # Parse action text to human-readable format
            step = self._parse_action_to_step(action)
            if step:
                steps.append(step)
        
        return steps if steps else ["Session recorded but no specific actions identified"]

    def _parse_action_to_step(self, action_text: str) -> Optional[str]:
        """
        Parse browser-use action string into human-readable step.
        
        Args:
            action_text: Raw action string from browser-use agent
            
        Returns:
            Human-readable step description or None if not parseable
        """
        if not action_text:
            return None
        
        action_lower = action_text.lower()
        
        # Parse common action patterns
        if "click" in action_lower:
            # Extract element info if available
            if "element" in action_lower:
                # Try to extract element description
                return f"Click on {self._extract_element_info(action_text)}"
            return "Click on element"
        
        if "type" in action_lower or "input" in action_lower or "fill" in action_lower:
            return "Enter text in form field"
        
        if "scroll" in action_lower:
            if "down" in action_lower:
                return "Scroll down the page"
            elif "up" in action_lower:
                return "Scroll up the page"
            return "Scroll on the page"
        
        if "navigate" in action_lower or "goto" in action_lower or "go_to" in action_lower:
            return "Navigate to URL"
        
        if "wait" in action_lower:
            return "Wait for page to load"
        
        if "select" in action_lower:
            return "Select option from dropdown"
        
        if "hover" in action_lower:
            return "Hover over element"
        
        if "submit" in action_lower:
            return "Submit form"
        
        # Fallback: return truncated action text
        return action_text[:100] if len(action_text) > 100 else action_text

    def _extract_element_info(self, action_text: str) -> str:
        """Extract element description from action text."""
        # Simple extraction - look for common patterns
        import re
        
        # Look for text content
        text_match = re.search(r'text[=:]\s*["\']?([^"\']+)["\']?', action_text, re.IGNORECASE)
        if text_match:
            return f'"{text_match.group(1)}"'
        
        # Look for id or class
        id_match = re.search(r'id[=:]\s*["\']?([^"\']+)["\']?', action_text, re.IGNORECASE)
        if id_match:
            return f'element with id "{id_match.group(1)}"'
        
        # Look for button, link, etc.
        if "button" in action_text.lower():
            return "button"
        if "link" in action_text.lower():
            return "link"
        if "input" in action_text.lower():
            return "input field"
        
        return "element"

    async def _handle_video_recording(self, has_issues: bool) -> Optional[str]:
        """
        Handle video recording based on whether issues were detected.
        
        - If issues detected OR error occurred: SAVE the video
        - If no issues: DELETE the video (save storage)
        
        Args:
            has_issues: Whether any issues were detected during the run
            
        Returns:
            Path to saved video if issues found, None otherwise
        """
        if not self.enable_recording:
            return None
        
        # Check if we have a video to process
        # Video is recorded at the browser context level through Playwright
        video_source = await self._get_video_path_from_browser()
        
        if not video_source:
            self.logger.debug("No video recording available")
            return None
        
        if has_issues:
            # SAVE: Move video to permanent storage
            safe_persona_name = self.persona.name.replace(" ", "_").lower()
            safe_site = self.site_url.replace("https://", "").replace("http://", "").replace("/", "_")[:30]
            
            video_filename = f"{self.test_id}_{safe_persona_name}_{safe_site}.webm"
            permanent_path = RECORDINGS_DIR / video_filename
            
            try:
                shutil.move(str(video_source), str(permanent_path))
                self.video_path = str(permanent_path)
                self.logger.info(f"Video saved for debugging: {permanent_path}")
                return str(permanent_path)
            except Exception as e:
                self.logger.error(f"Failed to save video: {e}")
                return None
        else:
            # DELETE: No issues, discard the video to save storage
            try:
                if os.path.exists(video_source):
                    os.remove(video_source)
                    self.logger.debug(f"Video discarded (no issues): {video_source}")
            except Exception as e:
                self.logger.warning(f"Failed to delete video: {e}")
            return None

    async def _get_video_path_from_browser(self) -> Optional[str]:
        """
        Get video recording path from browser session.
        
        Note: This requires the browser context to be configured with 
        record_video_dir when created in test_orchestrator.
        
        Returns:
            Path to the video file or None if not available
        """
        try:
            if not self.browser_session:
                return None
            
            # Access the Playwright browser context
            context = getattr(self.browser_session, '_context', None)
            if not context:
                return None
            
            # Get pages from context
            pages = context.pages
            if not pages:
                return None
            
            # Get video from the first page
            page = pages[0]
            video = page.video
            if video:
                video_path = await video.path()
                return str(video_path)
            
            return None
        except Exception as e:
            self.logger.debug(f"Could not get video path: {e}")
            return None
