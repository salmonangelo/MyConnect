export interface PitchSceneMeta {
  id: string;
  number: string;
  shortTitle: string;
  headline: string;
  act: string;
}

export const PITCH_SCENES: PitchSceneMeta[] = [
  { id: "scene-1", number: "01", shortTitle: "Hook", headline: "Every enquiry answered. Every lead owned.", act: "MyConnect · The Orchestrators" },
  { id: "scene-2", number: "02", shortTitle: "Crew", headline: "The Orchestrators", act: "Team" },
  { id: "scene-3", number: "03", shortTitle: "The Problem", headline: "Why enquiries slip away", act: "Problem" },
  { id: "scene-4", number: "04", shortTitle: "How Big", headline: "Market scale & response speed", act: "Opportunity" },
  { id: "scene-5", number: "05", shortTitle: "Story 1: The Form", headline: "Shorter forms generally convert better.", act: "Story · Step 1" },
  { id: "scene-6", number: "06", shortTitle: "Story 2: Peak Interest", headline: "Reach the customer while interest is hot.", act: "Story · Step 2" },
  { id: "scene-7", number: "07", shortTitle: "Story 3: Informed Caller", headline: "Full context before the human speaks.", act: "Story · Step 3" },
  { id: "scene-8", number: "08", shortTitle: "Overall Structure", headline: "End-to-end connected flow", act: "Architecture" },
  { id: "scene-9", number: "09", shortTitle: "Novelty", headline: "What makes MyConnect different", act: "Differentiation" },
  { id: "scene-10", number: "10", shortTitle: "Beyond Gyms", headline: "Same engine, new industry", act: "Expansion" },
  { id: "scene-11", number: "11", shortTitle: "Data Protection", headline: "Privacy by architecture", act: "Security" },
  { id: "scene-12", number: "12", shortTitle: "Deployment Cost", headline: "10–15 branches × 20–25 callers = 200–375 callers", act: "Unit Economics" },
  { id: "scene-13", number: "13", shortTitle: "Business Model", headline: "Simple, predictable B2B SaaS", act: "Commercials" },
  { id: "scene-14", number: "14", shortTitle: "Pilot & Transition", headline: "Controlled rollout with measurable gates", act: "Execution" },
  { id: "scene-15", number: "15", shortTitle: "Close", headline: "Every enquiry answered. Every lead owned.", act: "Scan & Try" },
];
