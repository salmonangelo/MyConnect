import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Book a Free Trial",
  description:
    "Submit a free trial enquiry for SLAM Fitness Studio in Chennai and get matched with your nearest branch.",
};

export default function EnquiryLayout({ children }: { children: React.ReactNode }) {
  return children;
}
