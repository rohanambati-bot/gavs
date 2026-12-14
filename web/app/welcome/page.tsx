import type { Metadata } from "next";
import { WelcomeScreen } from "@/components/public/welcome-screen";

export const metadata: Metadata = { title: "Welcome", description: "Digitizing Gold, Preserving Trust. Watch the introduction, inspect the evidence, or start a guided synthetic workshop experience. No login needed for this introduction." };
export default function WelcomePage() { return <WelcomeScreen />; }
