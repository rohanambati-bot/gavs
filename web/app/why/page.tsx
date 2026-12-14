import type { Metadata } from "next";
import { WhyScreen } from "@/components/public/why-screen";

export const metadata: Metadata = { title: "Why we're different", description: "Inspect the implemented trust rules, test evidence, privacy boundaries and demonstration limits behind Har Gram Hisab." };
export default function WhyPage() { return <WhyScreen />; }
