/** Public-site content shared across sections (kept out of component files). */

export const PUBLIC_NAV = [
  { to: '/#platform', label: 'Platform' },
  { to: '/#how-it-works', label: 'How it works' },
  { to: '/#methodology', label: 'Methodology' },
  { to: '/ai-assistant', label: 'Assistant' },
  { to: '/about', label: 'About' },
  { to: '/membership', label: 'Membership' },
] as const;

export interface FooterLink {
  to: string;
  label: string;
  /** Shown only when the app runs on simulated data (the live demo needs no account). */
  demoOnly?: boolean;
}

/**
 * Footer navigation. Every `to` is an existing route or an anchor on one
 * (checked by marketing/footer.test.tsx and e2e/round6.spec.ts). Terms of
 * service, privacy policy and contact are deliberately absent: none exists yet
 * (docs/PUBLIC_SITE_CONTENT.md §4).
 */
export const FOOTER_GROUPS: readonly { title: string; links: readonly FooterLink[]; note?: string }[] = [
  {
    title: 'Platform',
    links: [
      { to: '/#platform', label: 'The seven tools' },
      { to: '/#how-it-works', label: 'How it works' },
      { to: '/#anatomy', label: 'Anatomy of a setup' },
      { to: '/#risk', label: 'Risk management' },
      { to: '/ai-assistant', label: 'Research assistant' },
      { to: '/#methodology', label: 'Methodology' },
      { to: '/overview', label: 'Open the live demo', demoOnly: true },
    ],
  },
  {
    title: 'Company',
    links: [
      { to: '/about', label: 'About' },
      { to: '/about#approach-ai', label: 'Our approach to AI' },
      { to: '/about#risk-transparency', label: 'Risk and transparency' },
      { to: '/#faq', label: 'FAQ' },
    ],
    note: 'A graduation project. No public contact address has been published yet.',
  },
  {
    title: 'Membership',
    links: [
      { to: '/membership#plans', label: 'Plans' },
      { to: '/membership#compare', label: 'Compare features' },
      { to: '/membership#membership-faq', label: 'Membership FAQ' },
      { to: '/login', label: 'Sign in' },
      { to: '/register', label: 'Create account' },
    ],
  },
  {
    title: 'Legal',
    links: [
      { to: '/legal/risk-disclosure', label: 'Risk disclosure' },
      { to: '/legal/data-storage', label: 'Data stored in your browser' },
    ],
    note: 'Terms of service and privacy policy: in preparation, not yet published.',
  },
];

export interface FaqItem {
  q: string;
  a: string;
}

export const GENERAL_FAQ: FaqItem[] = [
  { q: 'Does the platform place trades for me?', a: 'No. It is analysis and decision support only. It never places, modifies or closes a trade.' },
  { q: 'What is in a signal?', a: 'Buy or sell, an entry, a stop, a target and the reasons it appeared. It can be wrong, so each one also says what would cancel it.' },
  { q: 'Have the signals been proven?', a: 'Not yet. The signal engine is experimental and still being tested on a demo account. No verified live results exist, and none are claimed.' },
  { q: 'What can I ask the assistant?', a: 'What could happen if price reaches a level, why a signal appeared, or what a trade would mean for your capital. It can make mistakes and it is not financial advice.' },
  { q: 'Are the numbers on this page real?', a: 'No. The prices and the signal shown on this website are an example made from simulated data, and they are labelled so.' },
  { q: 'Do I need an account?', a: 'To see signals and use the assistant, yes. This website explains every part without one.' },
];

export const MEMBERSHIP_FAQ: FaqItem[] = [
  { q: 'What does each plan cost?', a: 'Pricing has not been set by the project owner, so every plan shows “Pricing to be announced”.' },
  {
    q: 'Can I subscribe today?',
    a: 'Not yet: no billing service is connected. You can choose a plan and create an account. Nothing is charged.',
  },
  { q: 'Will my plan limit what I can see?', a: 'Not yet: these plans are not active. Inside the app, the prices of a signal need a subscription to the expert who publishes it.' },
  { q: 'Why are risk tools and analytics in every plan?', a: 'Because sizing risk correctly and seeing how past signals ended should never be a premium feature.' },
];

