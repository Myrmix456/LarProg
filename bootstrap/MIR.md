# Bootstrap MIR · LPMIR1

[check.larp](check.larp) runs name resolution, flow analysis, type checking and ownership analysis before calling [lower::generate](lower.larp). The generator takes a read-only symbol table, a read-only type pool and a caller-owned mutable slice of [mir::Inst](mir.larp). It returns the instruction count or a source issue. No C lowering function participates in this pass.

## Scope exits and specialization

The type checker records the resolved argument list on each call after checking its operands. Generic bodies repeat this step for each concrete instance using the original declaration as the pattern. Explicit and inferred calls use the same specialization queue.

A deferred call evaluates its operands in the registration block. Its entry shares the persistent cleanup stack with owner bindings. Each outgoing edge emits its own call or apply instruction referencing those dominating values. A failed operand exits through the previous stack. No runtime stack allocation or new opcode is required.

## Reading the dump

Run `larc run bootstrap/check.larp -O2 -- examples/result.larp --mir` from the repository root. The first line is `LPMIR1`. The second line gives the number of instructions. Each instruction then occupies seven lines in this order.

| Field | Meaning |
|---|---|
| op | Operation name |
| node | Source AST node ID, including for synthesized cleanup and jumps |
| id | Type pool ID, or zero for untyped control flow |
| x, y, z | Three signed integer operands, one per line |
| next | Next argument result, or zero at the end of the list |

Instruction numbers start at one. A value operand refers to an earlier instruction. Zero denotes an absent link. In memory, instruction zero stores the count in x and the first overflowing node in y. The CLI reserves eight instructions per AST table entry plus 512 slots. Exhaustion reports E204 before any dump is written.

Keep the checked graph, decoded string arena and type pool alive while consuming the in-memory instructions. IDs are local to that graph. This diagnostic format omits symbol spellings, decoded strings and layout tables. A standalone backend will need these tables or a richer serialization.

## Operands

A slot is identified by its declaration node. A label belongs to one function. Member and variant ordinals start at zero in declaration order. Result uses Ok = 0 and Err = 1. Operator and signature tokens follow the [lexer](lexer.larp).

| Operation | x | y | z |
|---|---|---|---|
| task, export, extern | Function symbol | Return type token kind | Concrete type list or zero |
| param | Declaration | Parameter type token kind | — |
| end | Function symbol | — | — |
| function | Function symbol | — | — |
| imm, string | Integer or boolean value, or offset in the decoded string arena | — | — |
| load, slot, address | Local declaration | — | — |
| init | Local declaration | Value | — |
| store | Destination address | Value | — |
| unary, binary | First value | Second value if present | Operator kind |
| record, array, call | Declaration, zero or function symbol | First argument result | Type argument list ID or zero |
| read, input, len, bytes, tag, heap, arena, allocator, alloc, borrow, edit | — | First argument result if present | Type argument list ID or zero |
| pack, unpack | Payload or tagged value | Variant ordinal | — |
| case.tag | Tagged value | — | — |
| field, field.ptr | Value or address | Member ordinal | — |
| indirect.ptr | Pointer to the place, with the pointee layout in the result type | — | — |
| index.ptr, scalar | Sequence base or text | Index | — |
| deref, materialize | Address or temporary | — | — |
| slice | Base | Lower bound or zero for start | Upper bound or zero for end |
| branch | Boolean value | True label | False label |
| label, jump | Label number | — | — |
| release, clear | Owner slot | — | — |
| return, show | Value | — | — |

For a call, follow y and then the next field on each argument result. This skips instructions inside nested argument expressions. The type on an internal place such as slot or field.ptr describes its stored value. The address operation represents a source-level pointer. A text index yields a Unicode scalar, while an array index yields an address followed by deref for a read.

## Control flow and resource lifetime

- The generator walks an expression twice. It propagates address requirements down the tree, then evaluates child nodes in source order. Assignment computes the destination before the right side.
- A cycle jumps back to its condition. A match evaluates its subject once and can enter its final arm without another comparison because analysis already established exhaustiveness.
- The error path of `?` unpacks the error, repacks it using the enclosing task's result type, releases owners and returns. The success path extracts the payload.
- Owners form a lexical stack. A move loads the old value and clears its slot. Explicit free releases and clears the slot. Cleanup visits slots in reverse order and treats a cleared slot as empty. Arena regions share their arena's lifetime.

[bootstrap/mir](../tests/integration/mir.py) checks structural invariants across the source corpus and compares execution of a subset with native code. [specialize.larp](specialize.larp) assigns synthetic symbols above the AST range to concrete generic tasks. The node field still identifies the original declaration. [constants.larp](constants.larp) resolves local and global constants before lowering. Their uses become imm or string instructions. The [LLVM backend](LLVM.md) consumes the in-memory instructions directly.
