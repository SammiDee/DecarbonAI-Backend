"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import { CheckCircle, Circle, Loader2 } from "lucide-react";

// API URL from environment variable with fallback for local dev
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Pipeline stages with display info
const PIPELINE_STAGES = [
    { id: "ingestion", label: "Reading Files", icon: "📥" },
    { id: "modeler", label: "Analyzing Data", icon: "🔍" },
    { id: "mapper", label: "Matching Carbon Data", icon: "🌍" },
    { id: "auditor", label: "Calculating Emissions", icon: "✅" },
    { id: "gap_detector", label: "Checking Quality", icon: "📊" },
];

interface ProgressEvent {
    event_type: string;
    stage: string | null;
    message: string;
    timestamp: string;
    progress?: {
        current?: number;
        total?: number;
        current_stage?: string;
        completed_stages?: string[];
    };
}

interface PipelineProgressProps {
    isActive: boolean;
    onComplete?: () => void;
}

export function PipelineProgress({ isActive, onComplete }: PipelineProgressProps) {
    const [events, setEvents] = useState<ProgressEvent[]>([]);
    const [currentStage, setCurrentStage] = useState<string | null>(null);
    const [completedStages, setCompletedStages] = useState<string[]>([]);
    const [isComplete, setIsComplete] = useState(false);
    const [hasError, setHasError] = useState(false);
    const [isConnected, setIsConnected] = useState(false);
    const eventSourceRef = useRef<EventSource | null>(null);
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const hasInitializedRef = useRef(false);
    const onCompleteRef = useRef(onComplete);

    // Keep onComplete ref up to date to avoid stale closures
    useEffect(() => {
        onCompleteRef.current = onComplete;
    }, [onComplete]);

    // Auto-scroll to latest message
    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [events]);

    // Process an incoming SSE event
    const processEvent = useCallback((data: ProgressEvent) => {
        // Skip keepalive/connected events
        if (data.event_type === "connected") {
            setIsConnected(true);
            return;
        }

        // Update events list (keep last 30 for performance)
        setEvents(prev => [...prev.slice(-29), data]);

        // Update current/completed stages from progress object
        if (data.progress) {
            if (data.progress.current_stage) {
                setCurrentStage(data.progress.current_stage);
            }
            if (data.progress.completed_stages) {
                setCompletedStages(data.progress.completed_stages);
            }
        }

        // Handle stage events directly
        if (data.event_type === "stage_start" && data.stage) {
            setCurrentStage(data.stage);
        }

        if (data.event_type === "stage_complete" && data.stage) {
            setCompletedStages(prev =>
                prev.includes(data.stage!) ? prev : [...prev, data.stage!]
            );
        }

        // Handle pipeline_start - confirms pipeline is running
        if (data.event_type === "pipeline_start") {
            setIsComplete(false);
            setHasError(false);
        }

        // Handle completion
        if (data.event_type === "pipeline_complete") {
            setIsComplete(true);
            setCurrentStage(null);
            // Use setTimeout to ensure state updates are processed
            setTimeout(() => {
                onCompleteRef.current?.();
            }, 500);
        }

        // Handle errors
        if (data.event_type === "error") {
            setHasError(true);
        }
    }, []);

    // Connect to SSE when active
    useEffect(() => {
        if (!isActive) {
            // Clean up if becoming inactive
            if (eventSourceRef.current) {
                eventSourceRef.current.close();
                eventSourceRef.current = null;
            }
            return;
        }

        // Only reset state on first mount, not on re-renders
        if (!hasInitializedRef.current) {
            hasInitializedRef.current = true;
            setEvents([]);
            setCurrentStage(null);
            setCompletedStages([]);
            setIsComplete(false);
            setHasError(false);
            setIsConnected(false);
        }

        // Don't create duplicate connections
        if (eventSourceRef.current) {
            return;
        }

        const eventSource = new EventSource(`${API_URL}/api/pipeline/stream`);
        eventSourceRef.current = eventSource;

        eventSource.onmessage = (event) => {
            try {
                const data: ProgressEvent = JSON.parse(event.data);
                processEvent(data);
                
                // Close connection after completion or error
                if (data.event_type === "pipeline_complete" || data.event_type === "error") {
                    eventSource.close();
                    eventSourceRef.current = null;
                }
            } catch (e) {
                console.error("Failed to parse SSE event:", e);
            }
        };

        eventSource.onerror = (e) => {
            console.error("SSE connection error:", e);
            // Don't treat connection close as error if pipeline completed
            if (!isComplete) {
                // Retry connection after a delay
                eventSource.close();
                eventSourceRef.current = null;
                
                // Retry after 2 seconds if still active
                setTimeout(() => {
                    if (isActive && !eventSourceRef.current) {
                        hasInitializedRef.current = false; // Allow re-init
                    }
                }, 2000);
            }
        };

        return () => {
            if (eventSourceRef.current) {
                eventSourceRef.current.close();
                eventSourceRef.current = null;
            }
        };
    }, [isActive, processEvent, isComplete]);

    // Get stage status for rendering
    const getStageStatus = (stageId: string): "pending" | "current" | "completed" => {
        if (completedStages.includes(stageId)) return "completed";
        if (currentStage === stageId) return "current";
        return "pending";
    };

    if (!isActive && events.length === 0) {
        return null;
    }

    return (
        <div className="bg-white/95 backdrop-blur-sm border border-slate-200 rounded-2xl shadow-xl overflow-hidden animate-in slide-in-from-bottom-4 fade-in">
            {/* Header */}
            <div className="px-6 py-4 border-b border-slate-100 bg-gradient-to-r from-emerald-50 to-teal-50">
                <h3 className="font-bold text-slate-800 flex items-center gap-2">
                    {isComplete ? (
                        <>
                            <CheckCircle className="w-5 h-5 text-emerald-500" />
                            Analysis Complete
                        </>
                    ) : hasError ? (
                        <>
                            <span className="text-red-500">❌</span>
                            Analysis Failed
                        </>
                    ) : (
                        <>
                            <Loader2 className="w-5 h-5 animate-spin text-emerald-600" />
                            Analyzing Your Data...
                        </>
                    )}
                </h3>
            </div>

            {/* Pipeline Visualization */}
            <div className="px-6 py-4 border-b border-slate-100">
                <div className="flex items-center justify-between gap-1">
                    {PIPELINE_STAGES.map((stage, idx) => {
                        const status = getStageStatus(stage.id);
                        return (
                            <div key={stage.id} className="flex items-center flex-1">
                                {/* Stage Node */}
                                <div className={`
                                    flex flex-col items-center justify-center
                                    transition-all duration-300
                                `}>
                                    <div className={`
                                        w-10 h-10 rounded-full flex items-center justify-center text-lg
                                        transition-all duration-300 shadow-sm
                                        ${status === "completed"
                                            ? "bg-emerald-500 text-white scale-100"
                                            : status === "current"
                                                ? "bg-emerald-100 border-2 border-emerald-500 scale-110 animate-pulse"
                                                : "bg-slate-100 text-slate-400 scale-90"
                                        }
                                    `}>
                                        {status === "completed" ? (
                                            <CheckCircle className="w-5 h-5" />
                                        ) : status === "current" ? (
                                            <span className="text-xl">{stage.icon}</span>
                                        ) : (
                                            <Circle className="w-4 h-4" />
                                        )}
                                    </div>
                                    <span className={`
                                        text-[10px] mt-1 text-center font-medium
                                        ${status === "current" ? "text-emerald-700" : "text-slate-500"}
                                    `}>
                                        {stage.label}
                                    </span>
                                </div>

                                {/* Connector Line */}
                                {idx < PIPELINE_STAGES.length - 1 && (
                                    <div className={`
                                        flex-1 h-0.5 mx-1 mt-[-18px] rounded
                                        transition-all duration-500
                                        ${completedStages.includes(PIPELINE_STAGES[idx + 1].id) ||
                                            (status === "completed" && getStageStatus(PIPELINE_STAGES[idx + 1].id) !== "pending")
                                            ? "bg-emerald-400"
                                            : "bg-slate-200"
                                        }
                                    `} />
                                )}
                            </div>
                        );
                    })}
                </div>
            </div>

            {/* Thinking Log */}
            <div className="px-6 py-3 max-h-48 overflow-y-auto bg-slate-50/50">
                <div className="space-y-1 font-mono text-xs">
                    {events.length === 0 && !isConnected ? (
                        <div className="text-slate-400 py-2 flex items-center gap-2">
                            <Loader2 className="w-3 h-3 animate-spin" />
                            Connecting to analysis pipeline...
                        </div>
                    ) : events.length === 0 && isConnected ? (
                        <div className="text-slate-400 py-2">Connected. Waiting for pipeline to start...</div>
                    ) : (
                        events.map((event, idx) => (
                            <div
                                key={idx}
                                className={`
                                    py-0.5 leading-relaxed
                                    ${event.event_type === "stage_start" ? "text-emerald-700 font-semibold" : ""}
                                    ${event.event_type === "stage_complete" ? "text-emerald-600" : ""}
                                    ${event.event_type === "thinking" ? "text-slate-600" : ""}
                                    ${event.event_type === "pipeline_complete" ? "text-emerald-700 font-bold" : ""}
                                    ${event.event_type === "error" ? "text-red-600" : ""}
                                `}
                            >
                                {event.message}
                                {event.progress?.current && event.progress?.total && (
                                    <span className="text-slate-400 ml-2">
                                        ({event.progress.current}/{event.progress.total})
                                    </span>
                                )}
                            </div>
                        ))
                    )}
                    <div ref={messagesEndRef} />
                </div>
            </div>

            {/* Progress Bar */}
            {!isComplete && !hasError && (
                <div className="px-6 py-3 border-t border-slate-100">
                    <div className="w-full bg-slate-200 rounded-full h-1.5 overflow-hidden">
                        <div
                            className="bg-gradient-to-r from-emerald-500 to-teal-500 h-full rounded-full transition-all duration-500"
                            style={{
                                width: `${(completedStages.length / PIPELINE_STAGES.length) * 100}%`
                            }}
                        />
                    </div>
                    <div className="text-xs text-slate-500 mt-1 text-right">
                        {completedStages.length} / {PIPELINE_STAGES.length} stages complete
                    </div>
                </div>
            )}
        </div>
    );
}
