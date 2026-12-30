# SQLite

[std.sqlite](sqlite.larp) loads the platform library on demand. Windows requires the system `winsqlite3.dll` and Linux requires `libsqlite3.so.0`. The client does not require C headers or a separate SQLite process.

The [complete example](../examples/sqlite.larp) creates an in-memory table, inserts parameters and reads a row. Run it with `larc run examples/sqlite.larp`.

| Operation | Return value on success |
|---|---|
| `open(path)` | A database handle. Use `":memory:"` for a temporary database. |
| `execute(db, sql)` | `true` for a single statement that returns no rows. |
| `prepare(db, sql)` | A statement handle for one SQL statement. Trailing whitespace is allowed. |
| `bind_i64(stmt, position, value)`, `bind_text(...)`, `bind_null(stmt, position)` | `true`. Bind parameters starting at 1 before the first step. |
| `step(stmt)` | `true` for each row, then `false` once execution ends. |
| `get_i64(stmt, column)`, `get_text(stmt, column)`, `is_null(stmt, column)` | A typed value from the current row. Column numbering starts at 0. |
| `finish(stmt)` | Releases the statement. A prior SQLite execution failure may also be reported here. |
| `close(db)` | Releases a connection after its statement has been finalized. |

All operations return `Result[..., text]`. The library supports 256 concurrent connections, each with a single active statement. A busy connection or stale handle returns an error. Different connections can work concurrently.

Use placeholders such as `?1` for input values and bind them separately. SQLite copies bound text, so its lifetime is independent of the LarProg caller. The getter copies the current column to the caller's text region and rejects malformed UTF-8 and embedded NUL. The integer and text getters require the corresponding SQLite storage class. Test nullable columns with `is_null`.

Always finish a statement before closing its database, including when binding or stepping fails. Saving a `Result` in a local variable lets you release the handle before returning the result. The [test suite](../tests/integration/sqlite.py) checks this lifetime, typed access, UTF-8 and file interoperability with Python's SQLite module.
