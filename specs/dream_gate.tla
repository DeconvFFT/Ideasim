----------------------------- MODULE dream_gate -----------------------------
(***************************************************************************)
(* The review gate of the Idea Sim dream pass (private/SPEC.md 4.3 step 7; *)
(* src/ideasim/dream.py). The design, not the code.                        *)
(*                                                                         *)
(* A note has a content version: every change to its body, status or       *)
(* promotion moves it. A proposal names its target note and the version    *)
(* it was drafted against, which is its precondition. The dream pass       *)
(* applies auto changes itself (dedupe, link repair, index, stale and      *)
(* wrong marks) and files gated changes (edit, delete, promote, a model    *)
(* merge, a mined pattern) as waiting proposals. Only the owner's Approve  *)
(* applies one, once, and only while its precondition holds; otherwise the *)
(* proposal goes stale. Applied, rejected and stale are final. OwnerEdit  *)
(* also stands for the owner redacting an event a proposal quotes: in the  *)
(* code the precondition is "target as drafted and quotes still check",    *)
(* and either change breaks it, which is all the model needs.              *)
(*                                                                         *)
(* tests/test_dream_gate_model.py explores this model breadth first (a     *)
(* transliteration, same actions and properties) and drives the real code  *)
(* against the same properties. Each mutation switch below, set TRUE in a  *)
(* copy of dream_gate.cfg, must make TLC report the property named next to *)
(* it; the test file shows the transliteration does.                       *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS Notes, Props, MaxVer,
          DreamAppliesGated,          \* the pass applies a waiting proposal: NoApplyWithoutApproval
          ApproveIgnoresPrecondition, \* approve applies a stale draft: NoStaleApply
          ApproveTwice,               \* approve runs again on an applied proposal: TerminalStable, and
                                      \* ApplyAtMostOnce with ApproveIgnoresPrecondition also TRUE
          RejectAfterApply,           \* reject flips an applied proposal: TerminalStable
          AutoTouchesGated,           \* an auto step edits a gated field: GatedChangesApproved
          ReopenStale                 \* a stale proposal is reopened: TerminalStable

Statuses == {"none", "waiting", "applied", "rejected", "stale"}
Terminal == {"applied", "rejected", "stale"}

VARIABLES ver,       \* ver[n]: content version of note n
          status,    \* status[p]: where proposal p stands
          target,    \* target[p]: the note p would change
          base,      \* base[p]: ver[target[p]] when p was drafted
          approved,  \* proposals the owner approved (history)
          applies,   \* applies[p]: times p's change was applied (capped at 2)
          gatedHist, \* <<note, proposal>> for every gated change the dream machinery made
          badApply,  \* an apply happened while ver[target[p]] # base[p]
          rogue      \* an auto step changed a gated field
vars == <<ver, status, target, base, approved, applies, gatedHist, badApply, rogue>>

TypeOK ==
    /\ ver \in [Notes -> 0..MaxVer]
    /\ status \in [Props -> Statuses]
    /\ target \in [Props -> Notes]
    /\ base \in [Props -> 0..MaxVer]
    /\ approved \subseteq Props
    /\ applies \in [Props -> 0..2]
    /\ gatedHist \subseteq (Notes \X Props)
    /\ badApply \in BOOLEAN
    /\ rogue \in BOOLEAN

Init ==
    /\ ver = [n \in Notes |-> 0]
    /\ status = [p \in Props |-> "none"]
    /\ target = [p \in Props |-> CHOOSE n \in Notes : TRUE]
    /\ base = [p \in Props |-> 0]
    /\ approved = {}
    /\ applies = [p \in Props |-> 0]
    /\ gatedHist = {}
    /\ badApply = FALSE
    /\ rogue = FALSE

\* The dream pass files a gated change against the target's current version.
Draft(p, n) ==
    /\ status[p] = "none"
    /\ status' = [status EXCEPT ![p] = "waiting"]
    /\ target' = [target EXCEPT ![p] = n]
    /\ base' = [base EXCEPT ![p] = ver[n]]
    /\ UNCHANGED <<ver, approved, applies, gatedHist, badApply, rogue>>

\* Apply p's change to its note. In the correct design only Approve uses it.
Apply(p) ==
    /\ ver[target[p]] < MaxVer
    /\ ver' = [ver EXCEPT ![target[p]] = @ + 1]
    /\ applies' = [applies EXCEPT ![p] = IF @ < 2 THEN @ + 1 ELSE @]
    /\ status' = [status EXCEPT ![p] = "applied"]
    /\ gatedHist' = gatedHist \cup {<<target[p], p>>}
    /\ badApply' = (badApply \/ ver[target[p]] # base[p])

\* The owner approves p: it applies while its precondition holds, else it goes stale. One transaction.
Approve(p) ==
    /\ \/ status[p] = "waiting"
       \/ ApproveTwice /\ status[p] = "applied"
    /\ approved' = approved \cup {p}
    /\ IF ver[target[p]] = base[p] \/ ApproveIgnoresPrecondition
          THEN /\ Apply(p)
               /\ UNCHANGED <<target, base, rogue>>
          ELSE /\ status' = [status EXCEPT ![p] = "stale"]
               /\ UNCHANGED <<ver, target, base, applies, gatedHist, badApply, rogue>>

\* The owner rejects p.
Reject(p) ==
    /\ \/ status[p] = "waiting"
       \/ RejectAfterApply /\ status[p] = "applied"
    /\ status' = [status EXCEPT ![p] = "rejected"]
    /\ UNCHANGED <<ver, target, base, approved, applies, gatedHist, badApply, rogue>>

\* An auto change (dedupe, link repair, index, a mark) touches a note without the gate. It moves the note's
\* version, which is what makes a waiting proposal on it go stale. The mutant also changes a gated field.
DreamAuto(n) ==
    /\ ver[n] < MaxVer
    /\ ver' = [ver EXCEPT ![n] = @ + 1]
    /\ rogue' = (rogue \/ AutoTouchesGated)
    /\ UNCHANGED <<status, target, base, approved, applies, gatedHist, badApply>>

\* A run or the owner edits a note outside the gate (MemoryStore.update_body). Not a gate violation.
OwnerEdit(n) ==
    /\ ver[n] < MaxVer
    /\ ver' = [ver EXCEPT ![n] = @ + 1]
    /\ UNCHANGED <<status, target, base, approved, applies, gatedHist, badApply, rogue>>

\* Each pass re-checks waiting proposals and marks those whose precondition broke as stale.
Revalidate(p) ==
    /\ status[p] = "waiting"
    /\ ver[target[p]] # base[p]
    /\ status' = [status EXCEPT ![p] = "stale"]
    /\ UNCHANGED <<ver, target, base, approved, applies, gatedHist, badApply, rogue>>

\* Mutant: the pass applies a waiting proposal itself.
DreamApply(p) ==
    /\ DreamAppliesGated
    /\ status[p] = "waiting"
    /\ Apply(p)
    /\ UNCHANGED <<target, base, approved, rogue>>

\* Mutant: a stale proposal is reopened.
Reopen(p) ==
    /\ ReopenStale
    /\ status[p] = "stale"
    /\ status' = [status EXCEPT ![p] = "waiting"]
    /\ UNCHANGED <<ver, target, base, approved, applies, gatedHist, badApply, rogue>>

\* The precheck finds nothing new: the pass writes nothing.
QuietPass == UNCHANGED vars

Next ==
    \/ \E p \in Props, n \in Notes : Draft(p, n)
    \/ \E p \in Props : Approve(p) \/ Reject(p) \/ Revalidate(p) \/ DreamApply(p) \/ Reopen(p)
    \/ \E n \in Notes : DreamAuto(n) \/ OwnerEdit(n)
    \/ QuietPass

Spec == Init /\ [][Next]_vars

\* --- properties -------------------------------------------------------------
NoApplyWithoutApproval == \A p \in Props : applies[p] > 0 => p \in approved
ApplyAtMostOnce == \A p \in Props : applies[p] <= 1
NoStaleApply == ~badApply
GatedChangesApproved == (\A h \in gatedHist : h[2] \in approved) /\ ~rogue
AppliedWasApproved == \A p \in Props : status[p] = "applied" => p \in approved
TerminalStable == [][\A p \in Props : status[p] \in Terminal => status'[p] = status[p]]_vars
=============================================================================
