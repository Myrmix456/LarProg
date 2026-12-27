#include "lp.h"
Layout layouts[LIMIT];
int last_type;
int find_record(Token t) {
  for (int i = FIRST_TYPE; i < last_type; i++)
    if ((layouts[i].kind == REC || layouts[i].kind == CHOICE) &&
        !layouts[i].spec && same_global(t, layouts[i].name))
      return i;
  return 0;
}
int new_type(int kind, Token name) {
  if (last_type == LIMIT)
    FAIL(name, 315, "type limit", "split input");
  int id = last_type++;
  layouts[id] = (Layout){.kind = kind, .name = name};
  snprintf(layouts[id].code, 24, "%%t%d", id);
  return id;
}
void plain(int type, Token t) {
  if (resource(type) || type == PTR || layouts[type].kind == SLICE)
    FAIL(t, 405, "borrowed field", "store values instead of addresses");
}
int resource_type(int storage, int elem, Token t) {
  plain(elem, t);
  for (int j = FIRST_TYPE; j < last_type; j++)
    if (layouts[j].storage == storage && layouts[j].elem == elem)
      return j;
  bool owner = storage == ARENA_TYPE || storage == POOL_TYPE;
  int id = new_type(owner ? storage : SLICE, t);
  layouts[id].storage = storage;
  layouts[id].size = owner ? 8 : storage == LEASE_TYPE ? 24 : 16;
  layouts[id].elem = elem;
  return id;
}
int slice_type(int elem, Token t) { return view_type(elem, t, false); }
int view_type(int elem, Token t, bool mut) {
  plain(elem, t);
  for (int i = FIRST_TYPE; i < last_type; i++)
    if (!layouts[i].storage && layouts[i].kind == SLICE &&
        layouts[i].mutable_view == mut && layouts[i].elem == elem)
      return i;
  int id = new_type(SLICE, t);
  layouts[id].mutable_view = mut;
  layouts[id].size = 16;
  layouts[id].elem = elem;
  return id;
}
int sequence(int elem, int count, Token t) {
  plain(elem, t);
  int size = elem < FIRST_TYPE ? 8 : layouts[elem].size;
  if (count < 1 || count > 65536 / size)
    FAIL(t, 323, "invalid array length", "use 1 to 65536 bytes of storage");
  for (int i = FIRST_TYPE; i < last_type; i++)
    if (layouts[i].kind == ARRAY && layouts[i].elem == elem &&
        layouts[i].count == count)
      return i;
  int id = new_type(ARRAY, t);
  layouts[id].elem = elem;
  layouts[id].count = count;
  layouts[id].size = size * count;
  layouts[id].has_text = layouts[elem].has_text;
  return id;
}
void add_variant(int type, Node *p) {
  Layout *l = &layouts[type];
  if (p->type)
    plain(p->type, p->t);
  Node **tail = &l->fields;
  for (; *tail; tail = &(*tail)->next)
    if (!l->result && same((*tail)->t, p->t))
      FAIL(p->t, 350, "duplicate variant", "choose distinct variant names");
  if (p->t.len == 1 && source[p->t.pos] == '_')
    FAIL(p->t, 351, "reserved pattern", "use a named variant");
  *tail = p;
  p->id = l->count++;
  int bytes = !p->type ? 0 : p->type < FIRST_TYPE ? 8 : layouts[p->type].size;
  if (bytes + 8 > 65536)
    FAIL(p->t, 352, "choice too large", "reduce the largest payload");
  if (l->size < bytes + 8)
    l->size = bytes + 8;
  l->has_text |= layouts[p->type].has_text;
}
void add_member(int type, Node *p) {
  Layout *l = &layouts[type];
  plain(p->type, p->t);
  Node **tail = &l->fields;
  for (; *tail; tail = &(*tail)->next)
    if (same((*tail)->t, p->t))
      FAIL(p->t, 316, "duplicate field", "choose distinct names");
  *tail = p;
  p->id = l->count++;
  l->has_text |= layouts[p->type].has_text;
  l->size += p->type < FIRST_TYPE ? 8 : layouts[p->type].size;
  if (l->size > 65536)
    FAIL(p->t, 317, "record too large", "reduce inline storage");
}
