#include "lp.h"
#include "utf8.h"
#include <ctype.h>
char strings[2097154];
Token tokens[LIMIT + 1];
bool same(Token a, Token b) {
  return a.len == b.len &&
         !memcmp(source + a.pos, source + b.pos, (size_t)a.len);
}
void scan(const char *file, size_t len) {
  files[0] = file;
  file_count = 1;
  starts[0] = 0;
  scan_unit(0, len);
}
void scan_unit(int unit, size_t len) {
  static const char *words[] = {
      "task",   "bind",   "vary",   "give",   "when",  "else", "cycle",
      "unsafe", "show",   "true",   "false",  "i64",   "bool", "record",
      "text",   "free",   "mut",    "choice", "match", "use",  "pub",
      "const",  "extern", "export", "void",   "c_int", NULL};
  static const char *pairs[] = {"->", "<-", "==", "!=", "<=", ">=", NULL};
  int n = 0, i = starts[unit];
  if (len >= sizeof source) {
    source[sizeof source - 1] = 0;
    FAIL(((Token){0, i, 0, unit}), 101, "source too large",
         "split files below 1 MiB");
  }
  source[len] = 0;
  for (; i < (int)len; i++)
    if (!source[i])
      FAIL(((Token){0, i, 1, unit}), 102, "NUL byte", "save as UTF-8 text");
  i = starts[unit];
  while (i < (int)len) {
    int s = i, c = (unsigned char)source[i++];
    if (isspace(c))
      continue;
    if (c == '/' && source[i] == '/') {
      while (source[i] && source[i] != '\n')
        i++;
      continue;
    }
    Token t = {c, s, 1, unit};
    if (isalpha(c) || c == '_') {
      while (isalnum((unsigned char)source[i]) || source[i] == '_')
        i++;
      t.k = ID;
      for (int j = 0; words[j]; j++)
        if (strlen(words[j]) == (size_t)(i - s) &&
            !memcmp(source + s, words[j], i - s))
          t.k = TASK + j;
    } else if (isdigit(c)) {
      while (isdigit((unsigned char)source[i]))
        i++;
      t.k = NUM;
      if (source[i] == '.' && isdigit((unsigned char)source[i+1])) {
        i++;
        while (isdigit((unsigned char)source[i])) i++;
        t.k = LP_REAL;
      }
    } else if (c == '\'') {
      const char *p = source + i;
      if (*p == '\\') {
        ++p;
        if (!*p || !strchr("nrt\"\\'", *p))
          FAIL(t, 106, "unknown escape", "escape a single character");
        ++p;
      } else if (*p == '\'' || decode_utf8(&p) < 32)
        FAIL(t, 103, "invalid character", "quote one character");
      if (*p != '\'')
        FAIL(t, 103, "invalid character", "quote one character");
      i = (int)(p - source) + 1;
      t.k = LP_RUNE;
    } else if (c == '"') {
      int dest = i;
      while (source[i] && source[i] != '"' && source[i] != '\n' &&
             source[i] != '\r') {
        char ch = source[i++];
        if (ch == '\\') {
          switch (source[i++]) {
          case 'n':
            ch = '\n';
            break;
          case 'r':
            ch = '\r';
            break;
          case 't':
            ch = '\t';
            break;
          case '"':
            ch = '"';
            break;
          case '\\':
            break;
          default:
            FAIL(t, 106, "unknown escape",
                 "use n, t, r, quote or backslash after backslash");
          }
        }
        strings[dest++] = ch;
      }
      strings[dest] = 0;
      const char *u = strings + s + 1;
      while (*u)
        if (decode_utf8(&u) < 0)
          FAIL(t, 107, "invalid UTF-8", "save text as UTF-8");
      if (source[i] != '"')
        FAIL(t, 103, "unterminated string", "close the quote on this line");
      i++;
      t.k = STR;
    } else {
      for (int j = 0; pairs[j]; j++)
        if (!memcmp(source + s, pairs[j], 2)) {
          t.k = ARROW + j;
          i++;
          break;
        }
      if (t.k == c && (c == '<' || c == '>') && source[i] == c) {
        t.k = c == '<' ? LP_SHL : LP_SHR;
        i++;
      }
      if (t.k == c && !strchr("?.[](){}:;,=+-*/%&!<>^|~", c))
        FAIL(t, 104, "unknown character",
             "use ASCII identifiers and operators");
    }
    t.len = i - s;
    if (n == 65536)
      FAIL(t, 105, "token limit", "split the program");
    tokens[n++] = t;
  }
  tokens[n] = (Token){END, i, 0, unit};
}
