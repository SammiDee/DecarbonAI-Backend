"""
Progress Manager: Real-time pipeline progress tracking via SSE.

This module provides a centralized, thread-safe mechanism for agents to
broadcast user-friendly progress updates that stream to the frontend.

Usage:
    from src.core.progress import get_progress_manager
    
    pm = get_progress_manager()
    pm.start_agent("modeler", "Understanding your data...")
    pm.think("Found electricity consumption: 3,000 kWh")
    pm.complete_agent("modeler", "Analyzed 12 expenses")
"""
import asyncio
import json
import logging
import threading
from collections import deque
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List, Deque, Tuple

logger = logging.getLogger(__name__)


class AgentStage(str, Enum):
    """Pipeline stages with user-friendly names."""
    INGESTION = "ingestion"
    MODELER = "modeler"
    MAPPER = "mapper"
    AUDITOR = "auditor"
    FUNDING_SCANNER = "funding_scanner"
    GAP_DETECTOR = "gap_detector"


# User-friendly display names for each stage
STAGE_DISPLAY_NAMES = {
    AgentStage.INGESTION: "Reading Files",
    AgentStage.MODELER: "Analyzing Data",
    AgentStage.MAPPER: "Matching Carbon Data",
    AgentStage.AUDITOR: "Calculating Emissions",
    AgentStage.FUNDING_SCANNER: "Scanning Funding Opportunities",
    AgentStage.GAP_DETECTOR: "Checking Data Quality",
}

# Stage icons for frontend
STAGE_ICONS = {
    AgentStage.INGESTION: "📥",
    AgentStage.MODELER: "🔍",
    AgentStage.MAPPER: "🌍",
    AgentStage.AUDITOR: "✅",
    AgentStage.FUNDING_SCANNER: "💰",
    AgentStage.GAP_DETECTOR: "📊",
}

# Ordered list of stages
PIPELINE_STAGES = [
    AgentStage.INGESTION,
    AgentStage.MODELER,
    AgentStage.MAPPER,
    AgentStage.AUDITOR,
    AgentStage.FUNDING_SCANNER,
    AgentStage.GAP_DETECTOR,
]


@dataclass
class ProgressEvent:
    """A single progress event to be sent via SSE."""
    event_type: str  # "stage_start", "thinking", "stage_complete", "pipeline_complete", "error"
    stage: Optional[str]
    message: str
    timestamp: str
    progress: Optional[Dict[str, Any]] = None  # {"current": 3, "total": 10}
    
    def to_sse(self) -> str:
        """Format as SSE data line."""
        data = asdict(self)
        return f"data: {json.dumps(data)}\n\n"


class ProgressManager:
    """
    Thread-safe progress manager for pipeline status updates.
    
    Uses a deque as an event buffer that SSE clients read from.
    Events are also stored for late-joining clients.
    """
    
    _instance: Optional["ProgressManager"] = None
    _lock = threading.Lock()
    
    def __init__(self):
        self._events: Deque[ProgressEvent] = deque(maxlen=100)
        self._current_stage: Optional[AgentStage] = None
        self._completed_stages: List[AgentStage] = []
        self._is_running: bool = False
        self._subscribers: List[Tuple[asyncio.Queue, asyncio.AbstractEventLoop]] = []
        self._event_lock = threading.Lock()
    
    @classmethod
    def get_instance(cls) -> "ProgressManager":
        """Get singleton instance."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance
    
    def _reset_internal(self) -> None:
        """Internal reset - assumes lock is already held."""
        self._events.clear()
        self._current_stage = None
        self._completed_stages = []
        self._is_running = False
    
    def reset(self) -> None:
        """Reset for a new pipeline run."""
        with self._event_lock:
            self._reset_internal()
    
    def start_pipeline(self) -> None:
        """Mark pipeline as started."""
        with self._event_lock:
            self._reset_internal()  # Use internal reset to avoid deadlock
            self._is_running = True
            self._emit(ProgressEvent(
                event_type="pipeline_start",
                stage=None,
                message="Starting carbon analysis...",
                timestamp=datetime.now().isoformat(),
                progress={"stages": [s.value for s in PIPELINE_STAGES]}
            ))
    
    def start_agent(self, stage: str, message: str) -> None:
        """Signal that an agent has started working."""
        try:
            agent_stage = AgentStage(stage)
        except ValueError:
            logger.warning(f"Unknown stage: {stage}")
            agent_stage = None
        
        with self._event_lock:
            self._current_stage = agent_stage
            display_name = STAGE_DISPLAY_NAMES.get(agent_stage, stage)
            icon = STAGE_ICONS.get(agent_stage, "⚙️")
            
            self._emit(ProgressEvent(
                event_type="stage_start",
                stage=stage,
                message=f"{icon} {display_name}: {message}",
                timestamp=datetime.now().isoformat(),
                progress=self._get_progress_info()
            ))
    
    def think(self, message: str, detail: Optional[str] = None) -> None:
        """Emit a 'thinking' message showing current work."""
        with self._event_lock:
            full_message = f"   • {message}"
            if detail:
                full_message += f" — {detail}"
            
            self._emit(ProgressEvent(
                event_type="thinking",
                stage=self._current_stage.value if self._current_stage else None,
                message=full_message,
                timestamp=datetime.now().isoformat()
            ))
    
    def progress(self, current: int, total: int, message: str) -> None:
        """Emit a progress update with count."""
        with self._event_lock:
            self._emit(ProgressEvent(
                event_type="thinking",
                stage=self._current_stage.value if self._current_stage else None,
                message=f"   • {message}",
                timestamp=datetime.now().isoformat(),
                progress={"current": current, "total": total}
            ))
    
    def complete_agent(self, stage: str, summary: str) -> None:
        """Signal that an agent has completed."""
        try:
            agent_stage = AgentStage(stage)
        except ValueError:
            agent_stage = None
        
        with self._event_lock:
            if agent_stage and agent_stage not in self._completed_stages:
                self._completed_stages.append(agent_stage)
            
            display_name = STAGE_DISPLAY_NAMES.get(agent_stage, stage)
            
            self._emit(ProgressEvent(
                event_type="stage_complete",
                stage=stage,
                message=f"✓ {display_name}: {summary}",
                timestamp=datetime.now().isoformat(),
                progress=self._get_progress_info()
            ))
    
    def complete_pipeline(self, summary: str) -> None:
        """Signal pipeline completion."""
        with self._event_lock:
            self._is_running = False
            self._emit(ProgressEvent(
                event_type="pipeline_complete",
                stage=None,
                message=f"🎉 {summary}",
                timestamp=datetime.now().isoformat(),
                progress=self._get_progress_info()
            ))
    
    def error(self, message: str) -> None:
        """Signal an error occurred."""
        with self._event_lock:
            self._is_running = False
            self._emit(ProgressEvent(
                event_type="error",
                stage=self._current_stage.value if self._current_stage else None,
                message=f"❌ {message}",
                timestamp=datetime.now().isoformat()
            ))
    
    def _get_progress_info(self) -> Dict[str, Any]:
        """Get current progress state."""
        return {
            "current_stage": self._current_stage.value if self._current_stage else None,
            "completed_stages": [s.value for s in self._completed_stages],
            "total_stages": len(PIPELINE_STAGES),
            "completed_count": len(self._completed_stages),
            "is_running": self._is_running
        }
    
    def _safe_put(self, queue: asyncio.Queue, event: ProgressEvent) -> None:
        """Helper to put event in queue safely (runs in loop)."""
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    def _emit(self, event: ProgressEvent) -> None:
        """Add event to buffer and notify subscribers."""
        self._events.append(event)
        
        # Notify async subscribers (thread-safe)
        # Since _emit is called from a worker thread, we must schedule
        # the queue update on the main event loop.
        for queue, loop in self._subscribers:
            if loop.is_running():
                # Use call_soon_threadsafe to interact with asyncio primitives from another thread
                loop.call_soon_threadsafe(self._safe_put, queue, event)
    
    def subscribe(self) -> asyncio.Queue:
        """Subscribe to receive events (for SSE endpoint)."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=50)
        
        # Capture the current loop (where the SSE endpoint runs)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning("ProgressManager.subscribe called without running loop, using new loop")
            loop = asyncio.new_event_loop()
            
        self._subscribers.append((queue, loop))
        
        # Send recent events to catch up
        with self._event_lock:
            for event in self._events:
                try:
                    queue.put_nowait(event)
                except asyncio.QueueFull:
                    break
        
        return queue
    
    def unsubscribe(self, queue: asyncio.Queue) -> None:
        """Unsubscribe from events."""
        # Remove tuple containing this queue
        for i, (q, _) in enumerate(self._subscribers):
            if q is queue:
                self._subscribers.pop(i)
                break
    
    def get_current_state(self) -> Dict[str, Any]:
        """Get current pipeline state (for polling fallback)."""
        with self._event_lock:
            return {
                "is_running": self._is_running,
                "current_stage": self._current_stage.value if self._current_stage else None,
                "current_stage_display": STAGE_DISPLAY_NAMES.get(self._current_stage) if self._current_stage else None,
                "completed_stages": [s.value for s in self._completed_stages],
                "completed_count": len(self._completed_stages),
                "total_stages": len(PIPELINE_STAGES),
                "recent_messages": [e.message for e in list(self._events)[-5:]]
            }


# Singleton accessor
def get_progress_manager() -> ProgressManager:
    """Get the global ProgressManager instance."""
    return ProgressManager.get_instance()
