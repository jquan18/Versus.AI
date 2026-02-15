import type { FixProposal } from '@/app/lib/types';

/**
 * Build pre-built FixProposal objects with exact code diffs for the demo targets.
 * code_before values are copied character-for-character from the actual source files.
 */
export function buildDemoFixProposals(testId: string): FixProposal[] {
  const now = new Date().toISOString();

  // ── Proposal 1: P0 — SignInFormBug (disabled buttons) ──
  const proposal1: FixProposal = {
    proposal_id: `demo-fix-signinbug-${testId.slice(0, 8)}`,
    test_id: testId,
    issue_id: `rc-${testId}-signinbug`,
    issue_text:
      'All interactive elements on /signinbug have the `disabled` HTML attribute set, preventing any user interaction. Submit button, Google sign-in, and X sign-in are all unclickable.',
    severity: 'P0',
    affected_component: 'SignInFormBug',
    // Each code_before block includes the full button with its unique SVG,
    // making find-and-replace unambiguous (no ordering dependency).
    code_fixes: [
      {
        file_path: 'src/components/auth/SignInFormBug.tsx',
        language: 'tsx',
        code_before: `              <button disabled className="inline-flex items-center justify-center gap-3 py-3 text-sm font-normal text-gray-700 transition-colors bg-gray-100 rounded-lg px-7 hover:bg-gray-200 hover:text-gray-800 dark:bg-white/5 dark:text-white/90 dark:hover:bg-white/10 cursor-not-allowed opacity-70">
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 20 20"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M18.7511 10.1944C18.7511 9.47495 18.6915 8.94995 18.5626 8.40552H10.1797V11.6527H15.1003C15.0011 12.4597 14.4654 13.675 13.2749 14.4916L13.2582 14.6003L15.9087 16.6126L16.0924 16.6305C17.7788 15.1041 18.7511 12.8583 18.7511 10.1944Z"
                    fill="#4285F4"
                  />
                  <path
                    d="M10.1788 18.75C12.5895 18.75 14.6133 17.9722 16.0915 16.6305L13.274 14.4916C12.5201 15.0068 11.5081 15.3666 10.1788 15.3666C7.81773 15.3666 5.81379 13.8402 5.09944 11.7305L4.99473 11.7392L2.23868 13.8295L2.20264 13.9277C3.67087 16.786 6.68674 18.75 10.1788 18.75Z"
                    fill="#34A853"
                  />
                  <path
                    d="M5.10014 11.7305C4.91165 11.186 4.80257 10.6027 4.80257 9.99992C4.80257 9.3971 4.91165 8.81379 5.09022 8.26935L5.08523 8.1534L2.29464 6.02954L2.20333 6.0721C1.5982 7.25823 1.25098 8.5902 1.25098 9.99992C1.25098 11.4096 1.5982 12.7415 2.20333 13.9277L5.10014 11.7305Z"
                    fill="#FBBC05"
                  />
                  <path
                    d="M10.1789 4.63331C11.8554 4.63331 12.9864 5.34303 13.6312 5.93612L16.1511 3.525C14.6035 2.11528 12.5895 1.25 10.1789 1.25C6.68676 1.25 3.67088 3.21387 2.20264 6.07218L5.08953 8.26943C5.81381 6.15972 7.81776 4.63331 10.1789 4.63331Z"
                    fill="#EB4335"
                  />
                </svg>
                Sign in with Google
              </button>`,
        code_after: `              <button className="inline-flex items-center justify-center gap-3 py-3 text-sm font-normal text-gray-700 transition-colors bg-gray-100 rounded-lg px-7 hover:bg-gray-200 hover:text-gray-800 dark:bg-white/5 dark:text-white/90 dark:hover:bg-white/10">
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 20 20"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M18.7511 10.1944C18.7511 9.47495 18.6915 8.94995 18.5626 8.40552H10.1797V11.6527H15.1003C15.0011 12.4597 14.4654 13.675 13.2749 14.4916L13.2582 14.6003L15.9087 16.6126L16.0924 16.6305C17.7788 15.1041 18.7511 12.8583 18.7511 10.1944Z"
                    fill="#4285F4"
                  />
                  <path
                    d="M10.1788 18.75C12.5895 18.75 14.6133 17.9722 16.0915 16.6305L13.274 14.4916C12.5201 15.0068 11.5081 15.3666 10.1788 15.3666C7.81773 15.3666 5.81379 13.8402 5.09944 11.7305L4.99473 11.7392L2.23868 13.8295L2.20264 13.9277C3.67087 16.786 6.68674 18.75 10.1788 18.75Z"
                    fill="#34A853"
                  />
                  <path
                    d="M5.10014 11.7305C4.91165 11.186 4.80257 10.6027 4.80257 9.99992C4.80257 9.3971 4.91165 8.81379 5.09022 8.26935L5.08523 8.1534L2.29464 6.02954L2.20333 6.0721C1.5982 7.25823 1.25098 8.5902 1.25098 9.99992C1.25098 11.4096 1.5982 12.7415 2.20333 13.9277L5.10014 11.7305Z"
                    fill="#FBBC05"
                  />
                  <path
                    d="M10.1789 4.63331C11.8554 4.63331 12.9864 5.34303 13.6312 5.93612L16.1511 3.525C14.6035 2.11528 12.5895 1.25 10.1789 1.25C6.68676 1.25 3.67088 3.21387 2.20264 6.07218L5.08953 8.26943C5.81381 6.15972 7.81776 4.63331 10.1789 4.63331Z"
                    fill="#EB4335"
                  />
                </svg>
                Sign in with Google
              </button>`,
        explanation:
          'Remove disabled attribute, cursor-not-allowed, and opacity-70 from the Google sign-in button to restore interactivity.',
      },
      {
        file_path: 'src/components/auth/SignInFormBug.tsx',
        language: 'tsx',
        code_before: `              <button disabled className="inline-flex items-center justify-center gap-3 py-3 text-sm font-normal text-gray-700 transition-colors bg-gray-100 rounded-lg px-7 hover:bg-gray-200 hover:text-gray-800 dark:bg-white/5 dark:text-white/90 dark:hover:bg-white/10 cursor-not-allowed opacity-70">
                <svg
                  width="21"
                  className="fill-current"
                  height="20"
                  viewBox="0 0 21 20"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path d="M15.6705 1.875H18.4272L12.4047 8.75833L19.4897 18.125H13.9422L9.59717 12.4442L4.62554 18.125H1.86721L8.30887 10.7625L1.51221 1.875H7.20054L11.128 7.0675L15.6705 1.875ZM14.703 16.475H16.2305L6.37054 3.43833H4.73137L14.703 16.475Z" />
                </svg>
                Sign in with X
              </button>`,
        code_after: `              <button className="inline-flex items-center justify-center gap-3 py-3 text-sm font-normal text-gray-700 transition-colors bg-gray-100 rounded-lg px-7 hover:bg-gray-200 hover:text-gray-800 dark:bg-white/5 dark:text-white/90 dark:hover:bg-white/10">
                <svg
                  width="21"
                  className="fill-current"
                  height="20"
                  viewBox="0 0 21 20"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path d="M15.6705 1.875H18.4272L12.4047 8.75833L19.4897 18.125H13.9422L9.59717 12.4442L4.62554 18.125H1.86721L8.30887 10.7625L1.51221 1.875H7.20054L11.128 7.0675L15.6705 1.875ZM14.703 16.475H16.2305L6.37054 3.43833H4.73137L14.703 16.475Z" />
                </svg>
                Sign in with X
              </button>`,
        explanation:
          'Remove disabled attribute, cursor-not-allowed, and opacity-70 from the X sign-in button to restore interactivity.',
      },
      {
        file_path: 'src/components/auth/SignInFormBug.tsx',
        language: 'tsx',
        code_before: `                <div>
                  <button disabled type="submit" className="w-full px-4 py-3 text-sm font-medium text-white transition rounded-lg bg-brand-500 shadow-theme-xs hover:bg-brand-600 cursor-not-allowed opacity-70">
                    Sign in
                  </button>
                </div>`,
        code_after: `                <div>
                  <button type="submit" className="w-full px-4 py-3 text-sm font-medium text-white transition rounded-lg bg-brand-500 shadow-theme-xs hover:bg-brand-600">
                    Sign in
                  </button>
                </div>`,
        explanation:
          'Remove disabled attribute, cursor-not-allowed, and opacity-70 from the submit button to allow form submission.',
      },
    ],
    verification_steps: [
      'Navigate to /signinbug',
      'Verify the Google sign-in button is clickable',
      'Verify the X sign-in button is clickable',
      'Fill in email and password, click Sign in \u2014 form should submit',
      'Confirm no cursor-not-allowed or opacity-70 styles remain',
    ],
    created_at: now,
  };

  // ── Proposal 2: P1 — SignInFormSmall (undersized submit button) ──
  const proposal2: FixProposal = {
    proposal_id: `demo-fix-signinsmall-${testId.slice(0, 8)}`,
    test_id: testId,
    issue_id: `rc-${testId}-signinsmall`,
    issue_text:
      'Submit button on /signinsmall is extremely undersized at 24\u00d724px (w-6 h-6) with text-[9px] font. Falls below WCAG 2.5.8 minimum target size.',
    severity: 'P1',
    affected_component: 'SignInFormSmall',
    code_fixes: [
      {
        file_path: 'src/components/auth/SignInFormSmall.tsx',
        language: 'tsx',
        code_before: `                <div>
                  <button
                    type="submit"
                    className="w-6 h-6 px-0 py-0 text-[9px] font-medium text-white rounded-sm bg-brand-500 hover:bg-brand-600"
                    aria-label="Sign in"
                  >
                    Sign
                  </button>
                </div>`,
        code_after: `                <div>
                  <button
                    type="submit"
                    className="w-full px-4 py-3 text-sm font-medium text-white rounded-lg bg-brand-500 shadow-theme-xs hover:bg-brand-600"
                    aria-label="Sign in"
                  >
                    Sign in
                  </button>
                </div>`,
        explanation:
          'Resize submit button from 24x24px (w-6 h-6) to full-width with proper padding. Change text from truncated "Sign" to "Sign in". Meets WCAG 2.5.8 minimum 44x44px target size.',
      },
    ],
    verification_steps: [
      'Navigate to /signinsmall',
      'Verify submit button is now full-width with readable "Sign in" text',
      'Verify button meets WCAG minimum touch target size (44x44px)',
      'Fill in email and password, click Sign in \u2014 form should submit',
      'Test on mobile viewport \u2014 button should be easy to tap',
    ],
    created_at: now,
  };

  return [proposal1, proposal2];
}
