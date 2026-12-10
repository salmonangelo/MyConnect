export const BRAND = {
  appName: "SLAM Connect",
  appSubtitle: "Fitness Studio CRM & Telecalling",
  orgName: "SLAM Fitness Studio",
  defaultWorkspaceSlug: "slam-fitness",
  city: "Chennai",
  disclaimerFooter: "Concept case study, not affiliated with SLAM Fitness Studio.",
  colors: {
    primary: "#2563eb",
    primaryHover: "#1d4ed8",
    obsidian: "#0f1f3d",
    charcoal: "#475569",
    canvas: "#fafcff",
    border: "#dce8fc",
  },
  fonts: {
    display: "Plus Jakarta Sans",
    mono: "JetBrains Mono",
  },
} as const;

/** Internal role keys stay unchanged; display labels map to SLAM studio hierarchy. */
export const ROLE_LABELS: Record<string, string> = {
  super_admin: "Head Office",
  branch_admin: "Studio Manager",
  team_leader: "Head Trainer",
  employee: "Fitness Consultant",
};

export const SLAM_SERVICES = [
  "Functional Training",
  "Fitness Bootcamp",
  "Body Transformation",
  "Weight Loss",
  "Weight Gain",
] as const;

export const SLAM_LEAD_SOURCES = [
  { value: "website_form", label: "Website Form" },
  { value: "walk_in", label: "Walk-in" },
  { value: "instagram", label: "Instagram" },
  { value: "referral", label: "Referral" },
  { value: "franchise_enquiry", label: "Franchise Enquiry" },
] as const;

export const SAMPLE_SIGNIN_ACCOUNTS = [
  { label: "Head Office", email: "headoffice@slamfit.example", scope: "All Chennai Studios" },
  { label: "Studio Manager (Kilpauk)", email: "kilpauk.manager@slamfit.example", scope: "Kilpauk Head Office" },
  { label: "Head Trainer (Kilpauk)", email: "kilpauk.trainer@slamfit.example", scope: "Kilpauk Floor Team" },
  { label: "Fitness Consultant", email: "aravind.klp@slamfit.example", scope: "EXT-101" },
] as const;
