"""Editable cut list. First column is a voice cue in seconds, on a 30 fps timeline."""

import itertools
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
out = root / "out/doc"


def shot(t, label, title, screen=None, sub=None, light=False, play=False):
    return {
        "at": round(t * 30),
        "label": label,
        "title": title,
        "screen": screen,
        "sub": sub,
        "light": light,
        "play": play,
    }


S = shot


def impact():
    return [
        S(0, "Gold is measured in milligrams.", "Trust isn’t.", "scale"),
        S(
            4.3,
            "Ramesh • goldsmith",
            "62.400 g",
            "receipt",
            "A necklace begins with a handover.",
            True,
        ),
        S(
            7.8,
            "When the records disagree",
            "Who pays|for the gap?",
            "loss",
            "A difference in weight can cost Ramesh his wages.",
        ),
        S(
            11.5,
            "Har Gram Hisab",
            "One job. Two voices.",
            None,
            "A record the jeweller and the karigar can both check.",
        ),
        S(
            14.2,
            "Ramesh’s phone",
            "No new app.",
            "chat",
            "The receipt arrives in a familiar chat.",
            True,
        ),
        S(
            19.7,
            "The choice is his",
            "Confirm it.|Question it.",
            "chat",
            "Both answers reach the jeweller.",
        ),
        S(
            22.6,
            "No smartphone?",
            "A keypad|is enough.",
            "menu",
            "Choose a language and enter a PIN.",
            False,
            True,
        ),
        S(
            27.1,
            "Four languages",
            "Hear the job.",
            "telugu",
            "English · Hindi · Kannada · Telugu",
            True,
            True,
        ),
        S(30, "First call", "Choose once.", "menu", "Ramesh selects Telugu."),
        S(
            34.1,
            "Next call",
            "Remembered.",
            "recall",
            "The greeting starts in Telugu.",
            False,
            True,
        ),
        S(
            38.2,
            "Same number",
            "PIN still|required.",
            "pin",
            "Job details stay behind the PIN.",
            True,
        ),
        S(
            41.3,
            "The necklace comes back",
            "1.620 g",
            "loss",
            "Above the agreed allowance. Who covers it?",
        ),
        S(
            45.5,
            "Proposed labour deduction",
            "₹19,947",
            "propose",
            "Ramesh can challenge the calculation.",
        ),
        S(48.03, "The karigar", "Says no.", "object", None, False, True),
        S(50.3, "Objection", "Settlement blocked.", "block"),
        S(
            53.1,
            "Replacement terms",
            "Both must|agree.",
            "revised",
            "The shop offers to absorb the difference.",
        ),
        S(
            56.1,
            "Before the return",
            "AI assists.",
            "pending",
            "A request for two more days waits for the owner.",
            True,
        ),
        S(
            59,
            "Owner approval",
            "Humans|decide.",
            "date",
            "The revised date goes back to Ramesh.",
        ),
        S(
            61.3,
            "Receipt check",
            "Verify it.",
            "check",
            "An entry both sides can check.",
            False,
            True,
        ),
        S(65.5, "Har Gram Hisab", "Brand", "end"),
        S(
            70.4,
            "For jewellers and karigars",
            "No new app. Even a keypad.",
            "scale",
            "No unilateral settlement.",
        ),
    ]


def build(name, shots, seconds):
    length = seconds * 30
    assert all(b["at"] > a["at"] for a, b in itertools.pairwise(shots))
    # Render continuous motion at 30fps. After the last animated frame each scene holds exactly still.
    unique = []
    for i, s in enumerate(shots):
        stop = shots[i + 1]["at"] if i + 1 < len(shots) else length
        move = 48 if s["play"] or s["screen"] in ("scale", "tests") else 34
        unique.extend(range(s["at"], min(stop, s["at"] + move)))
    music = f"audio/{name}-doc.wav"
    shutil.copyfile(out / f"{name}-mix.wav", root / "public" / music)
    props = {"shots": shots, "frames": length, "music": music}
    (out / f"{name}-studio.json").write_text(json.dumps(props, indent=2))
    if "sheet" in sys.argv:
        unique = [
            min(
                (shots[i + 1]["at"] if i + 1 < len(shots) else length) - 1, s["at"] + 47
            )
            for i, s in enumerate(shots)
        ]
    props["shots"] = [dict(s, at=unique.index(s["at"])) for s in shots]
    props["frames"] = len(unique)
    # Use a normal Remotion sequence clock so video decoders advance continuously.
    (out / f"{name}-indices.json").write_text(json.dumps(unique))
    work = out / (name + ("-sheet" if "sheet" in sys.argv else "-frames"))
    work.mkdir(exist_ok=True)
    (out / f"{name}-render.json").write_text(json.dumps(props))
    if "encode" not in sys.argv:
        subprocess.run(
            [
                "npx",
                "remotion",
                "render",
                "src/index.ts",
                "Documentary",
                str(work),
                "--sequence",
                "--image-format=jpeg",
                "--jpeg-quality=94",
                "--concurrency=8",
                "--muted",
                "--browser-executable="
                + os.environ.get("CHROMIUM_PATH", "/usr/bin/chromium"),
                "--props=" + str(out / f"{name}-render.json"),
                "--log=error",
            ],
            check=True,
        )
    if "sheet" in sys.argv:
        return
    images = [
        work / f"element-{index:0{len(str(len(unique)))}d}.jpeg"
        for index in range(len(unique))
    ]
    if not all(p.is_file() and p.stat().st_size for p in images):
        raise ValueError("Incomplete Remotion frame sequence")
    # Expand static reading holds with the exact same pixels; no narration is resampled or time-stretched.
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "image2pipe",
        "-framerate",
        "30",
        "-vcodec",
        "mjpeg",
        "-i",
        "-",
        "-i",
        str(out / f"{name}-mix.wav"),
        "-vf",
        "scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "17",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(out / f"{name}.mp4"),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        for i, p in enumerate(images):
            data = p.read_bytes()
            for _ in range(
                (unique[i + 1] if i + 1 < len(unique) else length) - unique[i]
            ):
                proc.stdin.write(data)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Film encoding failed")


if __name__ == "__main__" and sys.argv[1] == "impact":
    build("impact", impact(), 75)


def walkthrough():
    return [
        S(
            0,
            "Ramesh • goldsmith",
            "Every gram|has a record.",
            "scale",
            "But who holds the record?",
        ),
        S(
            3.3,
            "At the counter",
            "62.400 g",
            "receipt",
            "22K gold for one necklace.",
            True,
        ),
        S(
            7.7,
            "At the workbench",
            "8% agreed|wastage.",
            "draft",
            "Labour agreed at ₹25,000.",
        ),
        S(
            11.7,
            "A notebook and a phone call",
            "Two memories.|One agreement.",
            None,
            "Who gets to correct a mistake?",
            True,
        ),
        S(
            16.5,
            "If the accounts disagree",
            "Who decides?",
            "propose",
            "The jeweller or the karigar?",
        ),
        S(
            20.7,
            "Har Gram Hisab",
            "A shared record.",
            None,
            "Each person can question the terms.",
        ),
        S(
            24,
            "The shop owner",
            "A desk full|of decisions.",
            "book",
            "Orders, gold movements and deadlines.",
            True,
        ),
        S(28.7, "The artisan", "What if Ramesh|never signs in|to a website?", "pair"),
        S(
            33.1,
            "WhatsApp simulator",
            "No new app.",
            "chat",
            "The order arrives as a message.",
            True,
        ),
        S(
            37.6,
            "A receipt with a reply",
            "Confirm it.|Question it.",
            "chat",
            "Ramesh can challenge a mistake before work starts.",
        ),
        S(
            41.7,
            "Only a keypad phone?",
            "A call is enough.",
            "scale",
            "No mobile data required on the handset.",
        ),
        S(
            45.1,
            "Voice access",
            "Four spoken|languages.",
            "menu",
            "English · Hindi · Kannada · Telugu",
            True,
            True,
        ),
        S(
            49,
            "Private job details",
            "Enter a PIN.",
            "pin",
            "Keypad input works in the browser simulator.",
            False,
            True,
        ),
        S(
            53.2,
            "One necklace",
            "Two ways in.",
            "pair",
            "Chat or call. The job record stays the same.",
            True,
        ),
        S(
            58.8,
            "Designed for the workshop",
            "Let Ramesh choose.",
            None,
            "His phone. His language.",
        ),
        S(
            62,
            "Personalization",
            "A familiar|greeting.",
            "compare",
            "First call and return call",
            True,
        ),
        S(
            65.5,
            "First call • language menu",
            "Choose Telugu.",
            "menu",
            "Press 3. Confirm identity and enter the PIN.",
            False,
            True,
        ),
        S(
            69.3,
            "Next call • same registered number",
            "Telugu returns.",
            "recall",
            "The phone skips the language menu.",
            True,
            True,
        ),
        S(
            74.8,
            "Saved after PIN verification",
            "Choose once.|Remembered.",
            "prompt",
            "The saved preference is the language for that number.",
        ),
        S(
            79.4,
            "Returning karigar",
            "No repeat|registration.",
            "pin",
            "A recognized number still needs a PIN.",
            True,
            True,
        ),
        S(
            84.3,
            "Changed your mind?",
            "Press 8.",
            "change",
            "Choose a different language from the menu.",
            False,
            True,
        ),
        S(
            89.8,
            "One stored preference",
            "Ramesh stays|in control.",
            "compare",
            "He can change the language on his next call.",
            True,
        ),
        S(
            94.4,
            "Back to the necklace",
            "From issue to return.",
            None,
            "A request for two extra days.",
        ),
        S(
            98,
            "Owner view • draft",
            "Speak or type.",
            "input",
            "The offline parser fills the fields for review.",
            True,
        ),
        S(
            101.8,
            "New order • preview",
            "Check before|issuing.",
            "draft",
            "62.400 g · 22K · 8% · ₹25,000",
        ),
        S(
            105.4,
            "The shared receipt",
            "Due 18 Dec.",
            "receipt",
            "Both parties can see the delivery date.",
            True,
        ),
        S(
            109.1,
            "Karigar view",
            "Ramesh|confirms.",
            "confirm",
            "His decision becomes part of the job record.",
            False,
            True,
        ),
        S(
            112.7,
            "The workshop needs more time",
            "“Two more days.”",
            "call",
            "Browser simulation · scripted assistant",
            True,
            True,
        ),
        S(
            118,
            "Request read back",
            "18 Dec → 20 Dec",
            "words",
            "The assistant checks its understanding.",
        ),
        S(
            121.5,
            "Awaiting the owner",
            "AI assists.",
            "pending",
            "The proposal alone cannot move the date.",
            True,
        ),
        S(
            125.1,
            "Owner approves",
            "Humans decide.",
            "date",
            "The revised deadline reaches Ramesh.",
        ),
        S(
            128,
            "Final return",
            "55.788 g",
            "weights",
            "Account for the piece, scrap and recovered dust.",
            True,
        ),
        S(
            133,
            "After agreed wastage",
            "1.620 g",
            "gap",
            "A difference to explain. No automatic deduction.",
        ),
        S(
            137.8,
            "The jeweller’s proposal",
            "₹19,947",
            "propose",
            "Proposed deduction from labour.",
            False,
            True,
        ),
        S(
            142.8,
            "What Ramesh would receive",
            "₹5,053",
            "propose",
            "₹25,000 less ₹19,947. Ramesh has not agreed.",
            True,
        ),
        S(
            147.7,
            "Proposed terms",
            "One approval|isn’t enough.",
            "propose",
            "The karigar has a choice.",
        ),
        S(
            151.7,
            "Karigar’s response",
            "“Check the dust.”",
            "object",
            None,
            False,
            True,
        ),
        S(153.45, "Disputed", "Settlement blocked.", "block"),
        S(
            160.5,
            "The replacement",
            "The shop|absorbs it.",
            "revised",
            "The original deduction stays disputed.",
            True,
        ),
        S(
            163.3,
            "Back to Ramesh",
            "₹25,000",
            "revised",
            "New terms need fresh approval.",
            False,
            True,
        ),
        S(
            165.53,
            "Accepted by both parties",
            "Both agree.",
            "agreed",
            "The approved terms restore the full labour amount.",
        ),
        S(
            170.9,
            "Server validation",
            "The objection|stays on file.",
            "history",
            "The ledger retains the sequence of decisions.",
            True,
        ),
        S(
            176.7,
            "Outcome for Ramesh",
            "₹25,000 due.",
            "agreed",
            "The amount is agreed. No bank transfer took place.",
        ),
        S(
            181,
            "Two accountable parties",
            "Both must agree.",
            None,
            "Neither person can finalize a disputed settlement alone.",
            True,
        ),
        S(
            185,
            "An audit trail",
            "Each entry|links back.",
            "history",
            "A change can break the chain.",
        ),
        S(
            189.5,
            "Ledger check",
            "Verify the chain.",
            "verify",
            "The check looks for changes to recorded entries.",
            False,
            True,
        ),
        S(
            193.1,
            "Public receipt checker",
            "Check the code.",
            "check",
            "Compare a retained receipt against the ledger.",
            False,
            True,
        ),
        S(
            197,
            "Keypad access",
            "PIN required.",
            "pin",
            "The phone number alone does not unlock job details.",
            True,
        ),
        S(
            200.4,
            "Three incorrect attempts",
            "15 minute lockout.",
            None,
            "The system stores a PIN hash.",
        ),
        S(
            203.4,
            "Deadline request",
            "Propose. Review.|Then apply.",
            "pending",
            "AI prepares a request. The owner decides.",
            True,
        ),
        S(
            208.2,
            "How it connects",
            "Browser → API → ledger",
            None,
            "Next.js interface   /   FastAPI rules   /   SQLite practice shop",
        ),
        S(
            212.7,
            "Two access channels",
            "One account.",
            "pair",
            "Simulated calls and messages reach the same job.",
            True,
        ),
        S(
            215.6,
            "Verified regression run",
            "732 tests",
            "tests",
            "15 December 2026 · Local validation",
        ),
        S(
            222.8,
            "What the tests cover",
            "Dispute. Revision. Approval.",
            None,
            "The browser journey verifies that an objection blocks payment recording.",
            True,
        ),
        S(
            227.4,
            "Evidence you can revisit",
            "Try the guide.",
            "check",
            "Check the receipt from your own practice job.",
        ),
        S(
            231,
            "Jeweller view",
            "The day’s work.",
            "book",
            "A view of open jobs and gold held by karigars.",
            True,
        ),
        S(
            234.7,
            "Job record",
            "From issue|to settlement.",
            "owner",
            "Review gold, deadlines and agreed terms.",
        ),
        S(
            239.1,
            "Karigar view",
            "His own copy.",
            "confirm",
            "Ramesh can revisit the terms he accepted.",
            True,
        ),
        S(
            243.2,
            "Decisions in order",
            "A shared history.",
            "history",
            "Both sides can refer to the same agreement.",
        ),
        S(
            247.1,
            "In the shop",
            "One dashboard.",
            "book",
            "For the owner managing several jobs.",
            True,
        ),
        S(
            250,
            "In the workshop",
            "A familiar phone.",
            "pair",
            "For Ramesh, a choice of chat or voice.",
        ),
        S(
            253.6,
            "What changes",
            "From a notebook…",
            None,
            "One person keeps the record.",
            True,
        ),
        S(
            257,
            "One connected workflow",
            "…to a voice|for each side.",
            "agreed",
            "An objection must be resolved.",
        ),
        S(261, "Access to the account", "Who gets to take part?", "scale"),
        S(
            265.7,
            "No smartphone required",
            "No dashboard|to learn.",
            "menu",
            "A keypad can open the conversation.",
            True,
        ),
        S(
            269.3,
            "For the artisan",
            "A say in his pay.",
            "revised",
            "Ramesh can question a deduction.",
        ),
        S(
            275.1,
            "WhatsApp prototype",
            "No new app.",
            "chat",
            "One message carries the job terms.",
            True,
        ),
        S(
            278.4,
            "Voice prototype",
            "Even a keypad.",
            "recall",
            "A familiar language on the next call.",
        ),
        S(281.7, "Both parties approve", "No unilateral|settlement.", "agreed"),
        S(
            286.1,
            "The assistant proposes",
            "People decide.",
            "pending",
            "A changed deadline needs a human decision.",
            True,
        ),
        S(288.8, "Gold changes hands", "The record stays.", "check"),
        S(291.8, "Har Gram Hisab", "Brand", "end"),
        S(
            295.9,
            "Try it yourself",
            "Start the guided experience.",
            None,
            "Challenge the deduction. Verify your receipt.",
        ),
    ]


if __name__ == "__main__" and sys.argv[1] == "walkthrough":
    build("walkthrough", walkthrough(), 300)
