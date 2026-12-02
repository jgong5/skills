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

## The simplest solution that meets acceptance

Take the option with the least code and the fewest moving parts that meets
the acceptance targets; a gain past them does not pay for more code, because
every line is read, reviewed and kept working after the task closes. Count
what the next case of the same kind will cost too: an option that is
shorter today but must be edited again for each new case is not the
simpler one.

## Measure before deciding

When the choice turns on a number nobody has measured, measure it first and
let the figures pick the option. An estimate argued from memory is how the
wrong option gets built, and a measurement settles it for everyone at once.

## Reuse existing code and dependencies first

Use what the project already has, then the standard library and the
dependencies already installed, before writing or adding anything. A second
copy drifts from the first, and a new dependency costs every install.

## No generality for speculative needs

Build for the cases the requirement names; an option, mode, extension point
or abstraction no one needs yet waits until a second user does. Where an
abstraction already exists, a new case goes behind it, never in a branch
beside it. Generality costs now, and the need it guesses at tends to arrive
in another shape; this narrows what is supported, never how a fix is
written (the next principle).

## A fix covers the class its reason names

When the reason for a change applies to a class of things, write the change
as one rule over that class, not a list of the members seen so far: no list
of kinds, functions, files, nodes, models or architectures where the reason
names all of them. A list grows by one escalation and one patch for each
member found later, and each patch looks like a new problem. Narrow the
scope, what is supported, as the requirement does; not the mechanism. When
a narrow stopgap is chosen anyway, its code comment says it is one, a test
fails when what it stands in for changes, and an issue tracks the general
fix.

## Fix shared code, not callers

When shared code is wrong, fix it there once instead of working around it in
each caller (`rules.md`, Escalations, counts the caller-side patch as a
defect). Every caller left unpatched stays broken, and the workaround hides
the cause from the next reader. Code that is right but owned upstream, on
which the change only depends, is restated on this side under a test that
fails when the upstream behaviour changes, rather than edited there.

## Dependencies point one way, coupled by the data used

Keep the layers and package boundaries the project has: a lower layer does
not import an upper one, a module reaches another through its public entry,
a callee takes the fields it reads rather than the record they sit in, and
a host is extended through the hook it provides. Add no layer for a single
use. When a change cannot be made without breaking a boundary or working
around it, fix the structure first, as its own behaviour-preserving step;
when that outgrows the task or changes a public interface, escalate it
rather than add the workaround. A dependency that crosses a boundary or
rides a whole record carries every change on the far side into this code,
unseen in the signature.

## Each decision and each piece of state has one owner

A rule that more than one place applies lives in one module and the others
call it; state is changed by the module that owns it; an external system is
reached from one place. Two copies of a decision drift apart, and state that
several modules change makes call order a contract no signature states.

## Prefer reversible choices

Between options that meet acceptance alike, take the one cheaper to undo:
off by default behind a flag, added beside the old path rather than replacing
it. A choice made on partial knowledge is cheap to correct only when it can
be backed out.

## Follow the project's existing conventions

Name, place and shape new code the way the code beside it already does,
unless changing that convention is the requirement. A reader learns one
convention per job; a second one for the same job costs every later reader.

## Change public interfaces only when the requirement does

Keep the commands, flags, file formats and APIs that others call as they are
unless the requirement changes them, and extend an existing one before adding
another. Callers outside the change break without warning, and a published
interface is hard to take back. This is about what others call; an internal
signature takes only what it reads (Dependencies point one way).
