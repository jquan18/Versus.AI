// ── Shared Primitives ──
export { default as Header } from './Header';
export { default as PersonaIcon } from './PersonaIcon';
export { default as FormattedText } from './FormattedText';
export { default as MetricBar, MetricPill } from './MetricBar';
export { default as StatusBadge } from './StatusBadge';
export { default as FrustrationBar } from './FrustrationBar';
export { default as PanelCard } from './PanelCard';
export { default as SimulatedViewport } from './SimulatedViewport';
export { default as LogTerminal } from './LogTerminal';
export type { LogEntry } from './LogTerminal';

// ── Mission Control (Setup) ──
export { default as TacticalSetup } from './TacticalSetup';
export { default as AgentRoster } from './AgentRoster';
export { default as MissionSummary } from './MissionSummary';
export { default as MissionChat } from './MissionChat';

// ── Live Battle Feed ──
export { default as BattleHeader } from './BattleHeader';
export { default as BattleAgentCard } from './BattleAgentCard';
export { default as LiveBattleFeed } from './LiveBattleFeed';
export { default as LiveBrainView } from './LiveBrainView';
export { default as CIPipelineProgress } from './CIPipelineProgress';

// ── Post-Battle Debrief ──
export { default as RadarScoreChart } from './RadarScoreChart';
export { default as PersonaDropoff } from './PersonaDropoff';
export { default as ActionableInsights } from './ActionableInsights';
export { default as PostBattleDebrief } from './PostBattleDebrief';

// ── Notifications ──
export { default as AlertToast } from './AlertToast';
export type { AlertToastData } from './AlertToast';

// ── CI/CD ──
export { default as ProjectSelector } from './ProjectSelector';
export { default as CIPipelineView } from './CIPipelineView';
export { default as CIFixReview } from './CIFixReview';

// ── Modals ──
export { default as LogModal } from './LogModal';
export { default as RecruitModal } from './RecruitModal';

// ── Investigation Review ──
export { default as CodeDiffViewer } from './CodeDiffViewer';
export { default as IssueReviewCard } from './IssueReviewCard';
