import type { TestComplete, RootCause, TestCompleteAgentResult, TestTargetResult, Persona } from '@/app/lib/types';

export const DEMO_PATHS = new Set(['/signin', '/signinbug', '/signinsmall']);

/**
 * Returns true when runMode === 'ci' AND ciTargetPaths match exactly the 3 demo paths.
 */
export function isDemoMode(runMode: string, ciTargetPaths: string[]): boolean {
  if (runMode !== 'ci') return false;
  if (ciTargetPaths.length !== 3) return false;
  const normalized = new Set(ciTargetPaths.map((p) => p.trim()));
  if (normalized.size !== 3) return false;
  for (const p of normalized) {
    if (!DEMO_PATHS.has(p)) return false;
  }
  return true;
}

function randInt(min: number, max: number): number {
  return Math.floor(Math.random() * (max - min + 1)) + min;
}

function randFloat(min: number, max: number): number {
  return Math.round((Math.random() * (max - min) + min) * 100) / 100;
}

// -- Per-archetype behavior templates for each target --

interface TargetBehavior {
  completed: boolean;
  steps: [number, number]; // [min, max]
  metric: [number, number]; // [min, max] frustration
  quit_reason: string | null;
  issues: string[];
}

type ArchetypeBehaviors = Record<string, Record<string, TargetBehavior>>;

const ARCHETYPE_BEHAVIORS: ArchetypeBehaviors = {
  accessibility_focused: {
    signin:      { completed: true,  steps: [6, 8],  metric: [0.15, 0.3],  quit_reason: null, issues: [] },
    signinbug:   { completed: false, steps: [3, 4],  metric: [0.9, 0.95],  quit_reason: "Submit button has 'disabled' attribute \u2014 cannot click. Google and X buttons also disabled. All interactive elements are frozen.", issues: ['All buttons disabled', 'Nav links non-functional'] },
    signinsmall: { completed: false, steps: [3, 5],  metric: [0.85, 0.95], quit_reason: 'Submit button too small (24\u00d724px) \u2014 cannot reliably tap. Text shows only "Sign" which is confusing. Giving up after multiple attempts.', issues: ['Submit button 24x24px', 'Text truncated', 'Below WCAG 2.5.8 minimum'] },
  },
  speed_focused: {
    signin:      { completed: true,  steps: [3, 5],  metric: [0.1, 0.2],   quit_reason: null, issues: [] },
    signinbug:   { completed: false, steps: [3, 5],  metric: [0.8, 0.9],   quit_reason: 'All interactive buttons disabled \u2014 submit, Google, and X sign-in all have disabled attribute. Page is non-functional.', issues: ['All buttons disabled'] },
    signinsmall: { completed: true,  steps: [6, 9],  metric: [0.5, 0.65],  quit_reason: null, issues: ['Small button hard to tap'] },
  },
  security_focused: {
    signin:      { completed: true,  steps: [5, 7],  metric: [0.05, 0.15], quit_reason: null, issues: [] },
    signinbug:   { completed: false, steps: [4, 6],  metric: [0.85, 0.95], quit_reason: 'Submit button disabled, flagged as likely deployment error. All buttons have disabled attribute and cursor-not-allowed styling.', issues: ['All buttons disabled', 'Nav links are spans'] },
    signinsmall: { completed: true,  steps: [6, 8],  metric: [0.4, 0.55],  quit_reason: null, issues: ['Submit button below WCAG minimum target size'] },
  },
  custom: {
    signin:      { completed: true,  steps: [5, 8],  metric: [0.1, 0.25],  quit_reason: null, issues: [] },
    signinbug:   { completed: false, steps: [3, 5],  metric: [0.8, 0.9],   quit_reason: 'All buttons are disabled \u2014 cannot interact with any form elements. Page appears broken.', issues: ['All buttons disabled'] },
    signinsmall: { completed: false, steps: [4, 7],  metric: [0.65, 0.8],  quit_reason: 'Submit button is extremely small and hard to click. Gave up after several attempts.', issues: ['Submit button too small'] },
  },
};

function getBehavior(archetype: string, targetId: string): TargetBehavior {
  const archetypeBehaviors = ARCHETYPE_BEHAVIORS[archetype] || ARCHETYPE_BEHAVIORS.custom;
  return archetypeBehaviors[targetId] || archetypeBehaviors.signin;
}

function buildPersonaObservation(p: Persona, targetId: string): string {
  const behavior = getBehavior(p.archetype, targetId);
  const label = `${p.name} (${p.age}, ${p.archetype.replace(/_/g, '-')})`;

  if (targetId === 'signin') {
    return `${label} completed /signin successfully`;
  }
  if (targetId === 'signinbug') {
    if (p.archetype === 'security_focused') {
      return `${label} flagged the disabled buttons on /signinbug as a likely deployment error`;
    }
    return `${label} was completely blocked on /signinbug \u2014 all buttons disabled`;
  }
  // signinsmall
  if (behavior.completed) {
    return `${label} completed /signinsmall but noted the tiny submit button`;
  }
  return `${label} abandoned /signinsmall due to the tiny submit button (frustration ${randFloat(behavior.metric[0], behavior.metric[1])})`;
}

/**
 * Build a fully populated TestComplete object with curated demo results,
 * generating persona-specific agent results from the actual enabled personas.
 */
export function buildCuratedDemoResults(testId: string, personas?: Persona[]): TestComplete {
  // -- Target scores --
  const signinScore = randInt(75, 95);
  const signinbugScore = randInt(15, 35);
  const signinsmallScore = randInt(45, 65);

  const signinCompletion = randFloat(0.9, 1.0);
  const signinbugCompletion = randFloat(0.0, 0.1);
  const signinsmallCompletion = randFloat(0.4, 0.6);

  const target_results: Record<string, TestTargetResult> = {
    signin: {
      target_id: 'signin',
      target_name: '/signin',
      url: '/signin',
      is_control: true,
      composite_score: signinScore,
      completion_rate: signinCompletion,
    },
    signinbug: {
      target_id: 'signinbug',
      target_name: '/signinbug',
      url: '/signinbug',
      is_control: false,
      composite_score: signinbugScore,
      completion_rate: signinbugCompletion,
      delta_vs_control: signinbugScore - signinScore,
    },
    signinsmall: {
      target_id: 'signinsmall',
      target_name: '/signinsmall',
      url: '/signinsmall',
      is_control: false,
      composite_score: signinsmallScore,
      completion_rate: signinsmallCompletion,
      delta_vs_control: signinsmallScore - signinScore,
    },
  };

  // -- Agent results: generated per-persona --
  const enabledPersonas = personas?.filter((p) => p.enabled) ?? [];
  const targetIds = ['signin', 'signinbug', 'signinsmall'];

  const agent_results: TestCompleteAgentResult[] = [];
  for (const p of enabledPersonas) {
    for (const tid of targetIds) {
      const behavior = getBehavior(p.archetype, tid);
      agent_results.push({
        persona: p.name,
        site: `/${tid}`,
        target_id: tid,
        target_name: `/${tid}`,
        completed: behavior.completed,
        steps_taken: randInt(behavior.steps[0], behavior.steps[1]),
        final_metric_value: randFloat(behavior.metric[0], behavior.metric[1]),
        quit_reason: behavior.quit_reason,
        issues_detected: behavior.issues,
      });
    }
  }

  // -- Summary --
  const personaObservations = enabledPersonas.length > 0
    ? enabledPersonas.map((p) => {
        // Pick the most interesting target for each persona's observation
        const signinsmallBehavior = getBehavior(p.archetype, 'signinsmall');
        if (p.archetype === 'accessibility_focused' && !signinsmallBehavior.completed) {
          return buildPersonaObservation(p, 'signinsmall');
        }
        if (p.archetype === 'security_focused') {
          return buildPersonaObservation(p, 'signinbug');
        }
        // speed_focused and custom: mention signinbug blocking
        return buildPersonaObservation(p, 'signinbug');
      }).join('. ') + '.'
    : 'No personas were enabled for this test run.';

  const summary = [
    '/signin performed normally \u2014 all personas completed sign-in successfully. Form submits work correctly, OAuth buttons (Google, X) are functional, and navigation links operate as expected. This serves as a healthy baseline for comparison.',

    '/signinbug (P0 Critical) \u2014 ALL interactive elements have the `disabled` attribute set. The Submit button, Google sign-in button, and X sign-in button are all unclickable with `cursor-not-allowed opacity-70` styles applied. Navigation links appear to use `<span>` elements instead of proper `<Link>` components. This results in a 100% user drop-off rate \u2014 no persona could complete the sign-in flow.',

    '/signinsmall (P1 High) \u2014 The submit button is severely undersized at 24\u00d724px (`w-6 h-6`) with `text-[9px]` font showing only truncated text "Sign" instead of "Sign in". Form labels use compressed `text-xs` sizing with tight spacing. While technically clickable, the button falls far below WCAG minimum touch target guidelines (44\u00d744px).',

    `Persona-specific observations: ${personaObservations}`,
  ].join('\n\n');

  // -- Root causes (unchanged — these are target-level, not persona-specific) --
  const root_causes: RootCause[] = [
    {
      issue_id: `rc-${testId}-signinbug`,
      root_cause: 'All interactive elements on /signinbug have the `disabled` HTML attribute set, preventing any user interaction. Submit button, Google sign-in, and X sign-in are all unclickable. Navigation links use <span> instead of <Link>.',
      team: 'frontend',
      severity: 'P0',
      affected_component: 'SignInFormBug',
      target_ids: ['signinbug'],
      reproduction_steps: [
        'Navigate to /signinbug',
        'Attempt to click the "Sign in with Google" button \u2014 disabled',
        'Attempt to click the "Sign in with X" button \u2014 disabled',
        'Fill in email and password fields',
        'Attempt to click the "Sign in" submit button \u2014 disabled',
        'All buttons show cursor-not-allowed with opacity-70',
      ],
      suggested_fix: 'Remove disabled attribute and cursor-not-allowed opacity-70 from all buttons. Change <span> to <Link> for navigation.',
      occurrence_count: enabledPersonas.length || 3,
      is_recurring: false,
    },
    {
      issue_id: `rc-${testId}-signinsmall`,
      root_cause: 'Submit button on /signinsmall is extremely undersized at 24\u00d724px (w-6 h-6) with text-[9px] font. Button text shows only "Sign" instead of "Sign in". Falls below WCAG 2.5.8 minimum target size of 44\u00d744px.',
      team: 'frontend',
      severity: 'P1',
      affected_component: 'SignInFormSmall',
      target_ids: ['signinsmall'],
      reproduction_steps: [
        'Navigate to /signinsmall',
        'Fill in email and password',
        'Locate the submit button \u2014 only 24x24px',
        'Button text reads "Sign" (truncated from "Sign in")',
        'Attempt to tap on mobile \u2014 difficult to hit target',
        'Inspect element: w-6 h-6 px-0 py-0 text-[9px]',
      ],
      suggested_fix: 'Change submit button from w-6 h-6 px-0 py-0 text-[9px] to w-full px-4 py-3 text-sm. Increase label sizes.',
      occurrence_count: enabledPersonas.filter((p) => !getBehavior(p.archetype, 'signinsmall').completed).length || 2,
      is_recurring: false,
    },
  ];

  return {
    type: 'test_complete',
    test_id: testId,
    stopped: false,
    target_results,
    root_causes,
    agent_results,
    summary,
  };
}
