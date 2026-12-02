# Default principles

A designer, a design reviewer, a developer, a reviewer, an `advise`
analysis and an agent ruling on an escalation weigh a decision against these
when nothing the project states settles it. They choose how to build, never
what: goals and acceptance targets belong to the requirement. `rules.md`
binds every role as well; nothing here repeats or relaxes it.

The principles in force are this list plus the project's own principles
document, a layer on top of it in `<design_entry>`'s directory, indexed by
`<design_entry>`. The project's layer adds principles specific to the
project and may override one here; where the two conflict, the project's
wins. It need not link or restate this list: every reader reads both layers,
so a project document that never mentions this list leaves it in force.

This list names no case on purpose: every project reads it, and an example
from one project's domain pulls the reader toward that project's answer.
The project's layer is where its own Rulings are linked.

Acceptance and correctness come first; among the options that meet them,
take the one whose cost over the code's life is lowest. Code is read,
changed and kept working long after the task closes, and each principle
below lowers one part of that cost: the code to read, how far a change
reaches, how long a defect hides, and what a wrong decision costs to undo.
Where two principles pull apart, that total decides.

## KISS and YAGNI

Take the option with the least code and the fewest moving parts that meets
acceptance, and build only for the cases the requirement names: every line
is read, reviewed and kept working, and a need guessed at tends to arrive
in another shape.

- Use what the project already has, then the standard library and the
  dependencies already installed, before writing or adding anything.
- An option, mode, abstraction or layer waits until a second user needs it.
- Narrow what is supported, never how a rule is written: a fix for a class
  of cases covers the class (High cohesion, low coupling).

## High cohesion, low coupling

What changes together lives together, each module changes for one reason,
and a change lands in one module without crossing its boundary. When the
structure blocks a change, fix the structure first, as its own
behaviour-preserving step; when that outgrows the task or changes a public
interface, escalate it rather than work around it. A change that must be
repeated in several places, or that leaks through a boundary, is missed in
one of them sooner or later.

- Each decision, piece of state, mapping and external system has one home,
  and state lives with the code that changes it; input is cleaned once, at
  the trust boundary; one job is done one way, the way the code beside it
  already does it. This is DRY for decisions, not for code that merely
  looks alike.
- A rule that names a class of cases is written once over the class, not
  as a list of the members seen, and fixed where it is shared, not in each
  caller; the next case then touches one place.
- Dependencies point one way, through each module's public entry; a callee
  takes the fields it reads, not the record they sit in; a public interface
  takes its own types, never an internal form; a hook several parts use
  takes registrations, so none overwrites another.

## Make illegal states unrepresentable; fail fast

Let the structure refuse what is wrong instead of a runtime check or a
comment, and let a case nothing handles fail where it enters. A defect the
structure cannot express costs nothing; one that passes silently surfaces
far from its cause.

- A value that is valid only in one mode lives inside that mode's
  structure.
- A lifecycle is one object with an explicit state, keyed by an id that is
  never reused while it lives.
- Inputs pass a list of what is read, never a list of what is refused;
  matches name the cases they take, never all but one; a setting that
  would take no effect is refused when it is validated. A new field, variant
  or setting is then handled or refused, never silently absorbed.

## Measure first; prefer two-way doors

When a choice turns on a number nobody has measured, measure it and let the
figures pick; between options that meet acceptance alike, take the one
cheaper to undo, a two-way door. An estimate argued from memory is how the
wrong option gets built, and a choice made on partial knowledge is cheap to
correct only when it can be backed out.

- Measure the number the choice turns on before building on it.
- Prefer off by default behind a flag, added beside the old path rather
  than replacing it; change what others call, commands, flags, file formats
  and APIs, only when the requirement does, and extend before adding.
- A narrow stopgap, chosen anyway, says so in its code comment, has a test
  that fails when what it stands in for changes, and has an issue for the
  general fix.
