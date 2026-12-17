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
    shortTitle: "The Customer",
    headline: "Every lead starts with an opportunity.",
    act: "Act I · The Spark",
  },
  {
    id: "scene-2",
    number: "02",
    shortTitle: "The Problem",
    headline: "Interest is easy to generate. Converting it is the hard part.",
    act: "Act I · The Leak",
  },
  {
    id: "scene-3",
    number: "03",
    shortTitle: "The Introduction",
    headline: "One connected operating system for every branch.",
    act: "Act II · The Shift",
  },
  {
    id: "scene-4",
    number: "04",
    shortTitle: "Smart Geo-Routing",
    headline: "Nearest branch. Least-loaded consultant. Zero guesswork.",
    act: "Act II · Intelligence",
  },
  {
    id: "scene-5",
    number: "05",
    shortTitle: "The AI Voice Agent",
    headline: "Live multilingual conversations in seconds, not hours.",
    act: "Act II · Engagement",
  },
  {
    id: "scene-6",
    number: "06",
    shortTitle: "Human Takeover",
    headline: "AI handles the scale. Humans handle the relationships.",
    act: "Act III · Collaboration",
  },
  {
    id: "scene-7",
    number: "07",
    shortTitle: "Command Center",
    headline: "Complete visibility across every studio and every call.",
    act: "Act III · Control",
  },
  {
    id: "scene-8",
    number: "08",
    shortTitle: "Accountability",
    headline: "No lead left behind after the call ends.",
    act: "Act III · Follow-Through",
  },
  {
    id: "scene-9",
    number: "09",
    shortTitle: "Bigger Opportunity",
    headline: "Built for fitness. Repeatable for every multi-branch business.",
    act: "Act IV · Scale",
  },
  {
    id: "scene-10",
    number: "10",
    shortTitle: "The Closing",
    headline: "Every lead matters. Every conversation counts.",
    act: "Act IV · Vision",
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
    lng: 80.2417,
    consultants: [
      { name: "Aravind K.", activeLeads: 3, status: "Available", specialty: "Weight Loss & Bootcamp" },
      { name: "Priya S.", activeLeads: 7, status: "Busy", specialty: "Body Transformation" },
    ],
  },
  {
    id: "annanagar",
    name: "Anna Nagar Studio (Illustrative)",
    label: "Anna Nagar Hub",
    lat: 13.085,
    lng: 80.2101,
    consultants: [
      { name: "Karthik R.", activeLeads: 2, status: "Available", specialty: "Functional Training" },
      { name: "Meena V.", activeLeads: 6, status: "Busy", specialty: "Personal Training" },
    ],
  },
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

export const FUTURE_TARGET_MARKETS = [
  {
    id: "healthcare",
    title: "Healthcare & Dental Clinics",
    subtitle: "Future Target Market",
    pain: "Patients enquire across multiple city clinics; receptionists miss calls during OPD rush.",
    workflow: "Enquiry → Nearest Clinic → Multilingual AI Triage → Doctor Slot & Follow-up SLA",
    outcome: "Faster patient callbacks and zero missed diagnostic bookings.",
  },
  {
    id: "coaching",
    title: "Coaching & EdTech Centres",
    subtitle: "Future Target Market",
    pain: "Admission leads flood in during exam seasons; counsellors lose track on personal phones.",
    workflow: "Enquiry → Nearest Centre → AI Course Fit Call → Counsellor Takeover & Demo Class",
    outcome: "Higher counselling connect rates across regional centres.",
  },
  {
    id: "automotive",
    title: "Automobile Dealerships",
    subtitle: "Future Target Market",
    pain: "Test-drive requests sit unassigned between showrooms while buyers visit competitors.",
    workflow: "Enquiry → Nearest Showroom → AI Slot Confirmation → Sales Advisor Handover",
    outcome: "Consistent test-drive scheduling and showroom accountability.",
  },
  {
    id: "franchises",
    title: "Multi-City Service Franchises",
    subtitle: "Future Target Market",
    pain: "Franchise HQ lacks visibility into how local outlets handle paid marketing leads.",
    workflow: "Central Ad → Geo-Route → AI First Contact → HQ Audit & SLA Alerts",
    outcome: "Head-office control without slowing down local teams.",
  },
] as const;
