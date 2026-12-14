import type { Metadata } from "next";
import { WhyScreen } from "@/components/public/why-screen";

export const metadata: Metadata = { title: "Why we're different", description: "Follow a jeweller and karigar through a shared record, from the first parchi to an objection, revised settlement and a checkable receipt." };
export default function WhyPage() { return <WhyScreen />; }
