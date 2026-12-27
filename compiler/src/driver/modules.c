#include "lp.h"

// All token positions are byte offsets in a common source arena. A qualified
// symbol keeps its original source position but resolves in its target unit.
enum { PATH_CAP = 1024 };
typedef struct {
  Token alias;
  int target;
} Import;
typedef struct {
  char path[PATH_CAP];
  bool visiting;
  int imports;
  Import edges[MODULE_LIMIT];
} Unit;
typedef struct {
  int first, end;
  bool exported;
} Decl;
static Unit units[MODULE_LIMIT];
static Token raw[LIMIT + 1];
static Decl declarations[LIMIT];
static int used, decls;
static size_t bytes, prefix;

bool same_global(Token a, Token b) { return a.unit == b.unit && same(a, b); }
static bool path_equal(const char *a, const char *b) {
#ifdef _WIN32
  return _stricmp(a, b) == 0;
#else
  return strcmp(a, b) == 0;
#endif
}
static void visit(int unit);
static int load(const char *path, Token site) {
  for (int i = 0; i < file_count; i++)
    if (path_equal(files[i], path)) {
      if (units[i].visiting)
        FAIL(site, 501, "cyclic import", "remove the dependency cycle");
      return i;
    }
  if (file_count == MODULE_LIMIT)
    FAIL(site, 502, "module limit", "use fewer than 128 dependencies");
  FILE *fp = fopen(path, "rb");
  if (!fp)
    FAIL(site, 503, "module file not found",
         "check the .larp path relative to the entry file");
  if (bytes >= sizeof source) {
    fclose(fp);
    FAIL(site, 101, "source limit", "reduce combined source size");
  }
  int id = file_count++;
  strcpy(units[id].path, path);
  files[id] = units[id].path;
  starts[id] = (int)bytes;
  bytes += fread(source + bytes, 1, sizeof source - bytes, fp);
  if (ferror(fp)) {
    fclose(fp);
    FAIL(site, 504, "module read failed", "check file access");
  }
  fclose(fp);
  scan_unit(id, bytes);
  bytes++;
  visit(id);
  return id;
}
static void visit(int unit) {
  Unit *u = &units[unit];
  u->visiting = true;
  int start = used;
  for (int i = 0; tokens[i].k != END; i++) {
    if (used == LIMIT)
      FAIL(tokens[i], 105, "token limit", "reduce combined program size");
    raw[used++] = tokens[i];
  }
  int end = used, i = start;
  while (i < end && raw[i].k == LP_USE) {
    Token site = raw[i++], alias;
    char path[PATH_CAP];
    bool standard = i + 1 < end && raw[i].k == ID && raw[i].len == 3 &&
                    !memcmp(source + raw[i].pos, "std", 3) &&
                    raw[i + 1].k == '.';
    size_t n = standard ? strlen(ROOT_PATH "/") : prefix;
    if (n >= PATH_CAP)
      FAIL(site, 506, "import path too long", "shorten root path");
    memcpy(path, standard ? ROOT_PATH "/" : files[0], n);
    for (;;) {
      if (i == end || raw[i].k != ID)
        FAIL(site, 505, "invalid module name", "use ident or directory.ident");
      alias = raw[i++];
      if (n + (size_t)alias.len + 7 >= PATH_CAP)
        FAIL(alias, 506, "import path too long", "shorten module name");
      memcpy(path + n, source + alias.pos, (size_t)alias.len);
      n += alias.len;
      if (i == end || raw[i].k != '.')
        break;
      path[n++] = '/';
      i++;
    }
    strcpy(path + n, ".larp");
    if (i < end && raw[i].k == ID && raw[i].len == 2 &&
        !memcmp(source + raw[i].pos, "as", 2)) {
      if (++i == end || raw[i].k != ID)
        FAIL(site, 505, "invalid alias", "use as name");
      alias = raw[i++];
    }
    if (i == end || raw[i++].k != ';')
      FAIL(site, 505, "incomplete import", "terminate use with ;");
    for (int j = 0; j < u->imports; j++)
      if (same(alias, u->edges[j].alias))
        FAIL(alias, 507, "duplicate module alias",
             "choose a distinct alias with as");
    if (u->imports == MODULE_LIMIT)
      FAIL(site, 502, "import limit", "reduce imports");
    int target = load(path, site);
    u->edges[u->imports++] = (Import){alias, target};
  }
  while (i < end) {
    bool pub = raw[i].k == LP_PUB;
    Token initial = raw[i];
    if (pub)
      i++;
    int abi = 0;
    if (i < end && (raw[i].k == LP_EXTERN || raw[i].k == LP_EXPORT)) {
      abi = raw[i++].k;
      if (i < end && raw[i].k == STR) {
        if (strcmp(strings + raw[i].pos + 1, "C"))
          FAIL(raw[i], 514, "unknown ABI", "specify C");
        i++;
      }
      if (i == end || raw[i].k != TASK)
        FAIL(initial, 515, "expected task", "declare an extern or export task");
    }
    if (i == end || (raw[i].k != LP_CONST && raw[i].k != TASK &&
                     raw[i].k != RECORD && raw[i].k != CHOICE))
      FAIL(initial, 508, "expected a declaration",
           "place imports first and pub before a declaration");
    int first = i++;
    if (i == end || raw[i].k != ID)
      FAIL(initial, 202, "expected declaration name", "use an identifier");
    if (abi)
      raw[first].k = abi;
    if (raw[first].k == LP_CONST || abi == LP_EXTERN) {
      int brackets = 0;
      while (i < end && (brackets || raw[i].k != ';')) {
        if (raw[i].k == '[')
          brackets++;
        if (raw[i].k == ']' && brackets)
          brackets--;
        i++;
      }
      if (i == end)
        FAIL(initial, 202, "unterminated declaration", "terminate with ;");
      declarations[decls++] = (Decl){first, i + 1, pub};
      i++;
      continue;
    }
    while (i < end && raw[i].k != '{')
      i++;
    if (i == end)
      FAIL(initial, 202, "missing body", "open declaration with {");
    int nesting = 0;
    do {
      nesting += (raw[i].k == '{') - (raw[i].k == '}');
      i++;
    } while (i < end && nesting);
    if (nesting)
      FAIL(initial, 202, "unclosed body", "close declaration with }");
    declarations[decls++] = (Decl){first, i, pub};
  }
  u->visiting = false;
}
static Token qualify(Token alias, Token name) {
  Unit *u = &units[alias.unit];
  for (int j = 0; j < u->imports; j++)
    if (same(alias, u->edges[j].alias)) {
      name.unit = u->edges[j].target;
      name.k = QUAL_ID;
      for (int d = 0; d < decls; d++) {
        Decl item = declarations[d];
        if (!same_global(raw[item.first + 1], name))
          continue;
        if (!item.exported)
          FAIL(name, 509, "private declaration",
               "export with pub in the defining module");
        return name;
      }
      FAIL(name, 510, "unknown module member", "check the exported name");
    }
  FAIL(alias, 511, "module not imported", "add a use declaration");
  return name;
}
void modules(const char *file, size_t len) {
  scan(file, len);
  memset(units, 0, sizeof units);
  used = decls = 0;
  bytes = len + 1;
  prefix = 0;
  for (size_t j = 0; file[j]; j++)
    if (file[j] == '/' || file[j] == '\\')
      prefix = j + 1;
  if (prefix >= PATH_CAP)
    FAIL(tokens[0], 506, "directory path too long", "shorten the entry path");
  Token end = {END, (int)len, 0, 0};
  visit(0);
  // Dependency order within each pass, all layouts before task signatures.
  int out = 0;
  for (int pass = 0; pass < 3; pass++)
    for (int d = 0; d < decls; d++) {
      Decl decl = declarations[d];
      int kind = raw[decl.first].k;
      if ((kind == LP_CONST ? 0
           : (kind == TASK || kind == LP_EXTERN || kind == LP_EXPORT)
               ? 2
               : 1) != pass)
        continue;
      for (int i = decl.first; i < decl.end; i++) {
        Token t = raw[i];
        if (t.k == ID && i + 2 < decl.end && raw[i + 1].k == ':' &&
            raw[i + 2].k == ':') {
          if (i + 3 >= decl.end || raw[i + 3].k != ID)
            FAIL(t, 512, "invalid qualification", "use module::name");
          t = qualify(t, raw[i + 3]);
          i += 3;
        }
        tokens[out++] = t;
      }
    }
  tokens[out] = end;
}
