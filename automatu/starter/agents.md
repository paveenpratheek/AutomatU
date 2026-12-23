<!-- automatu: the workflow, added by automatu init. What you write outside these two lines stays yours. -->
## How this project is built

The plan is on the canvas **{canvas}**, in the totem **{plan}**. How each built
part works is explained in the totem **{works}**. Decisions and their reasons
are in this repository's GitX record (`.gitx`). AutomatU places the code under
the plan box it does, and says which boxes the code has moved past.

**Every step, in this order:**

1. **Plan it on the canvas first.** Each part gets a box in the plan totem: what
   it does and why, its steps as a checklist, and how anyone can test it by hand.
2. **Wait for the user's go, given in the chat.** Build nothing before it.
3. **Build it the GitX way** (the `gitx-workflow` skill). Search what was decided
   before working it out again. Record each decision, each idea turned down and
   each problem met as it happens, and name them in the commit that carries them
   out. `decided_by: "user"` only for what the user said or agreed to.
4. **Tick the box** once it is built: `- [x] what was done (abc1234)`, with the
   commit. Then explain the part in **{works}**.
5. **Ask AutomatU for notices** before new work. A box the code has moved past is
   reworded, or closed with the reason its words still hold.

**Rules:**

- Code is truth: what the code does decides where it belongs, not what the plan
  hoped.
- Say on the box in whole sentences what the part does, and say it again in the
  commit message. AutomatU places code by comparing the two: a box of a few loose
  words leaves its code not yet placed.
- One box at a time, and each commit serves one box. The commit message says what
  the code does in plain words and never names the box or its number.
- When a plan changes an earlier part, the plan says so and that part's box is
  updated before the go.
- Never move, change or delete what the user put on the canvas. Ask instead.
- The canvas cites GitX ids (`t-...`, commits) and never repeats what they say.
- Never amend, rebase or squash a commit that names thoughts: it cuts them off.

**Tools:** `automatu` for context (`outline` first, then the one `box` you need),
`notex` to read and write the canvas, `gitx` for code, commits and decisions. If
they are not connected, the user connects them with `automatu connect`.
<!-- automatu: end -->
