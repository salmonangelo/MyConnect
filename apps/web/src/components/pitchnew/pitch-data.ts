export interface PitchSceneMeta {
  id: string;
  number: string;
  shortTitle: string;
  headline: string;
  act: string;
}

export const PITCH_SCENES: PitchSceneMeta[] = [
  {
    id: "scene-1",
    number: "01",
    shortTitle: "Opening & Team",
    headline: "Every enquiry deserves a response. Every promise deserves to be kept.",
    act: "Act I · Team Orchestrators",
  },
  {
    id: "scene-2",
    number: "02",
    shortTitle: "The Customer",
    headline: "Meet Arjun — one free-trial form, zero room for delay.",
    act: "Act I · The Enquiry",
  },
  {
    id: "scene-3",
    number: "03",
    shortTitle: "The Problem",
    headline: "The real gap is between receiving an enquiry and converting it.",
    act: "Act I · The Leak",
  },
  {
    id: "scene-4",
    number: "04",
    shortTitle: "The Solution",
    headline: "One connected workspace from enquiry to membership.",
    act: "Act II · Unified OS",
  },
  {
    id: "scene-5",
    number: "05",
    shortTitle: "Geo-Routing",
    headline: "Right branch by location. Fair lead allocation by workload.",
    act: "Act II · Smart Routing",
  },
  {
    id: "scene-6",
    number: "06",
    shortTitle: "AI Voice Agent",
    headline: "AI handles repetitive qualification so humans focus on relationships.",
    act: "Act II · Conversation",
  },
  {
    id: "scene-7",
    number: "07",
    shortTitle: "Human Handover",
    headline: "Turning forgotten callbacks into trackable commitments.",
    act: "Act III · Follow-Through",
  },
  {
    id: "scene-8",
    number: "08",
    shortTitle: "Control & Trust",
    headline: "Branch-level control, head-office visibility, strict data separation.",
    act: "Act III · Governance",
  },
  {
    id: "scene-9",
    number: "09",
    shortTitle: "AI Intelligence",
    headline: "Research-backed conversation matching and faster answers.",
    act: "Act III · Differentiation",
  },
  {
    id: "scene-10",
    number: "10",
    shortTitle: "Business Model",
    headline: "₹4,999 Growth plan · ₹3,049 gross profit · 5.1x LTV : CAC.",
    act: "Act IV · Unit Economics",
  },
  {
    id: "scene-11",
    number: "11",
    shortTitle: "Beachhead Roadmap",
    headline: "10 Chennai studios → South India chains → Multi-branch services.",
    act: "Act IV · Expansion",
  },
  {
    id: "scene-12",
    number: "12",
    shortTitle: "The Closing",
    headline: "Every Lead. Every Branch. Every Opportunity.",
    act: "Act IV · Live Demo",
  },
];

export const TEAM_ORCHESTRATORS = [
  {
    name: "Srinithi",
    role: "Conversational AI Integration",
    focus: "AI voice flow, multilingual conversation & CRM extraction",
  },
  {
    name: "Kirubashini",
    role: "Experience Architect",
    focus: "End-to-end UX clarity across customer & consultant workspaces",
  },
  {
    name: "Pavithran",
    role: "Workflow & Systems Orchestrator",
    focus: "Lead routing, workload balancing, follow-ups & operational flow",
  },
  {
    name: "Salmon Angelo",
    role: "Cloud Infrastructure Strategist",
    focus: "Multi-branch deployment, telephony reliability & security",
  },
];

export interface ChennaiBranchPin {
  id: "kilpauk" | "annanagar";
  name: string;
  label: string;
  lat: number;
  lng: number;
  consultants: {
    name: string;
    activeLeads: number;
    status: "Available" | "Busy";
    specialty: string;
  }[];
}

export const ILLUSTRATIVE_BRANCHES: ChennaiBranchPin[] = [
  {
    id: "kilpauk",
    name: "Kilpauk Studio (Illustrative)",
    label: "Kilpauk Hub",
    lat: 13.0827,
    lng: 80.2425,
    consultants: [
      {
        name: "Karthik R.",
        activeLeads: 3,
        status: "Available",
        specialty: "Weight Loss & Functional",
      },
      {
        name: "Divya S.",
        activeLeads: 6,
        status: "Busy",
        specialty: "Strength & Mobility",
      },
    ],
  },
  {
    id: "annanagar",
    name: "Anna Nagar Studio (Illustrative)",
    label: "Anna Nagar Hub",
    lat: 13.085,
    lng: 80.2101,
    consultants: [
      {
        name: "Priya M.",
        activeLeads: 4,
        status: "Available",
        specialty: "Transformation & Rehab",
      },
      {
        name: "Vignesh K.",
        activeLeads: 5,
        status: "Available",
        specialty: "Athletic Conditioning",
      },
    ],
  },
];

export const ARJUN_PIN = {
  name: "Arjun (Illustrative Customer)",
  area: "Kilpauk / Chetpet Border, Chennai",
  lat: 13.0745,
  lng: 80.2412,
};

export const AI_DIALOGUE_SCRIPT = [
  {
    speaker: "ai" as const,
    time: "00:02",
    language: "Tamil + English",
    text: "வணக்கம் அர்ஜுன்! நீங்கள் எங்கள் gym-ல free trial கேட்டிருந்தீங்க. அதைப் பற்றி பேசலாமா?",
    translation: "Hello Arjun! You requested a free trial at our gym. Shall we discuss it?",
  },
  {
    speaker: "customer" as const,
    time: "00:07",
    language: "Tamil + English",
    text: "ஆமா, நான் weight loss காக தான் பார்க்கிறேன்.",
    translation: "Yes, I am looking specifically for weight loss.",
  },
  {
    speaker: "ai" as const,
    time: "00:11",
    language: "Tamil + English",
    text: "சூப்பர்! உங்களுக்கு எந்த நேரம் convenient? Morning or evening?",
    translation: "Super! Which time is convenient for you? Morning or evening?",
  },
  {
    speaker: "customer" as const,
    time: "00:16",
    language: "Tanglish",
    text: "Evening 7 PM okay. Also I want to speak with a consultant about personal training.",
    translation: "Evening 7 PM works — requesting human trainer details.",
  },
];

export const REAL_PRODUCT_EVIDENCE = [
  {
    id: "dashboard",
    title: "Super Admin: One View Across Every Branch",
    caption: "Head office monitors enquiries, branch performance & SLAs without compromising branch separation.",
    src: "/pitch/screenshots/02-super-admin-dashboard.png",
  },
  {
    id: "leads",
    title: "Branch-Level Control & Follow-Up Ownership",
    caption: "Each studio manages its own consultants, leads, call outcomes & due follow-ups.",
    src: "/pitch/screenshots/04-leads-crm.png",
  },
  {
    id: "analytics",
    title: "Funnel, CSAT & Conversion Visibility",
    caption: "Centralized reporting across branches with role-based access & controlled recording access.",
    src: "/pitch/screenshots/06-analytics.png",
  },
];

export const PRICING_PLANS = [
  {
    name: "Starter",
    price: "₹1,999",
    hot: false,
    features: ["3 seats", "1 branch", "Lead inbox"],
  },
  {
    name: "Growth ★",
    price: "₹4,999",
    hot: true,
    features: ["10 seats", "Geo-routing", "SLA alerts"],
  },
  {
    name: "Chain",
    price: "₹9,999",
    hot: false,
    features: ["Unlimited seats", "Branch analytics", "API access"],
  },
];

export const UNIT_ECONOMICS_SEGMENTS = [
  { label: "Gross profit", value: 3049, pct: 61, color: "#1955E8" },
  { label: "Telephony", value: 1200, pct: 24, color: "#9EBDFA" },
  { label: "AI & transcription", value: 300, pct: 6, color: "#F5A524" },
  { label: "Support", value: 300, pct: 6, color: "#12A150" },
  { label: "Infrastructure", value: 150, pct: 3, color: "#8B97AB" },
];

export const MARKET_RINGS = [
  { key: "SOM", figure: "250–400", label: "studios in 18 months", color: "#1955E8" },
  { key: "SAM", figure: "1,500–2,500", label: "fitness chains", color: "#7FA6F6" },
  { key: "TAM", figure: "All India", label: "multi-branch services", color: "#C9DBFB" },
];

export const REVENUE_PROJECTION = [
  { year: "Year 1", studios: "75 studios", amount: "₹48.5 L", heightPct: 18 },
  { year: "Year 2", studios: "400 studios", amount: "₹2.75 Cr", heightPct: 48 },
  { year: "Year 3", studios: "1,200 studios", amount: "₹8.70 Cr", heightPct: 100 },
];

export const COMPETITOR_MATRIX = [
  { name: "Zoho CRM", type: "General CRM", scores: [false, false, false, false], pct: 0, us: false },
  { name: "TeleCRM", type: "Dialer CRM", scores: [false, true, false, false], pct: 25, us: false },
  { name: "Exotel", type: "Cloud telephony", scores: [false, true, false, false], pct: 25, us: false },
  { name: "Gym software", type: "Billing & classes", scores: [false, false, false, false], pct: 0, us: false },
  { name: "SLAM Connect", type: "All in one", scores: [true, true, true, true], pct: 100, us: true },
];

export interface CustomerOriginPreset {
  id: string;
  area: string;
  lat: number;
  lng: number;
  nearestBranchId: "kilpauk" | "annanagar";
  distanceKm: string;
}

export const ILLUSTRATIVE_CUSTOMER_LOCATIONS: CustomerOriginPreset[] = [
  {
    id: "chetput",
    area: "Chetpet / Kilpauk Garden (Arjun)",
    lat: 13.0738,
    lng: 80.2431,
    nearestBranchId: "kilpauk",
    distanceKm: "1.1 km",
  },
  {
    id: "mogappair",
    area: "Mogappair East (Illustrative)",
    lat: 13.0842,
    lng: 80.1846,
    nearestBranchId: "annanagar",
    distanceKm: "2.8 km",
  },
  {
    id: "nungambakkam",
    area: "Nungambakkam (Illustrative)",
    lat: 13.0587,
    lng: 80.2433,
    nearestBranchId: "kilpauk",
    distanceKm: "2.7 km",
  },
];

export interface VoiceTurn {
  id: number;
  speaker: "ai" | "customer";
  speakerLabel: string;
  languageTag: string;
  text: string;
  englishMeaning: string;
  capturedField?: { key: string; value: string };
}

export const ILLUSTRATIVE_VOICE_DIALOGUE: VoiceTurn[] = [
  {
    id: 1,
    speaker: "ai",
    speakerLabel: "SLAM AI Voice Assistant",
    languageTag: "Tamil + English",
    text: "வணக்கம் அர்ஜுன்! நீங்கள் எங்கள் gym-ல free trial கேட்டிருந்தீங்க. அதைப் பற்றி பேசலாமா?",
    englishMeaning:
      "Hello Arjun! You requested a free trial at our gym. Can we talk about it now?",
  },
  {
    id: 2,
    speaker: "customer",
    speakerLabel: "Arjun (Prospective Member)",
    languageTag: "Tamil + English",
    text: "ஆமா, நான் weight loss காக தான் பார்க்கிறேன்.",
    englishMeaning: "Yes, I am specifically looking for weight loss.",
    capturedField: { key: "Fitness Goal", value: "Weight Loss" },
  },
  {
    id: 3,
    speaker: "ai",
    speakerLabel: "SLAM AI Voice Assistant",
    languageTag: "Tanglish",
    text: "சூப்பர்! உங்களுக்கு எந்த நேரம் convenient? Morning or evening?",
    englishMeaning: "Super! Which time is convenient for you? Morning or evening?",
    capturedField: { key: "Next Prompt", value: "Preferred Slot & Trial Day" },
  },
];

export const REAL_APP_SCREENSHOTS = [
  {
    id: "dashboard",
    title: "Head Office Command Center",
    caption: "Actual SLAM Connect Super Admin Dashboard — live enquiry, call & branch oversight.",
    src: "/pitch/screenshots/02-super-admin-dashboard.png",
  },
  {
    id: "analytics",
    title: "Branch & Conversion Analytics",
    caption: "Actual SLAM Connect Analytics view — studio performance and team comparisons.",
    src: "/pitch/screenshots/06-analytics.png",
  },
  {
    id: "telephony",
    title: "Central Telephony & Queue",
    caption: "Actual SLAM Connect Telephony console — active lines, extensions & call logs.",
    src: "/pitch/screenshots/03-central-telephony.png",
  },
  {
    id: "routing",
    title: "Smart Branch Routing",
    caption: "Actual SLAM Connect Routing & Queue screen — automated branch & consultant assignment.",
    src: "/pitch/screenshots/08-routing-and-queue.png",
  },
  {
    id: "workspace",
    title: "Consultant Call Workspace",
    caption: "Actual SLAM Connect Employee Workspace — post-call disposition, summary & follow-up.",
    src: "/pitch/screenshots/05-employee-workspace-disposition.png",
  },
  {
    id: "followups",
    title: "Follow-Up Accountability",
    caption: "Actual SLAM Connect Follow-Ups tracker — SLA timers and scheduled callbacks.",
    src: "/pitch/screenshots/09-followups.png",
  },
] as const;

export const ILLUSTRATIVE_BRANCH_CHART_DATA = [
  { branch: "Kilpauk (Demo)", enquiries: 64, connected: 58, trials: 29 },
  { branch: "Anna Nagar (Demo)", enquiries: 52, connected: 47, trials: 24 },
  { branch: "Adyar (Demo)", enquiries: 41, connected: 37, trials: 19 },
  { branch: "Velachery (Demo)", enquiries: 38, connected: 34, trials: 17 },
];
