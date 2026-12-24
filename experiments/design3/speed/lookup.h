/* SPDX-License-Identifier: Apache-2.0
 * Private experiment in sys_sdf.c. Only direct child module handles under
 * this annotation's root are indexed. Do not retain VPI strings or cache
 * across annotations. Delay data and the simulator graph remain in VVP.
 */
#include <stdio.h>

struct d3_instance {
    char *name;
    vpiHandle module;
};
static struct d3_instance *d3_table;
static size_t d3_size, d3_hits[2], d3_audits[2], d3_fallbacks[2];

static int d3_order(const void *lhs, const void *rhs)
{
    const struct d3_instance *a = lhs, *b = rhs;
    return strcmp(a->name, b->name);
}

static void d3_need(int condition, const char *problem)
{
    if (!condition) {
        fprintf(stderr, "Indexed simulation failed: %s\n", problem);
        abort();
    }
}

static void d3_begin(void)
{
    vpiHandle iter, item;
    size_t i, capacity = 0;
    d3_need(!d3_table && !d3_size, "recursive SDF call");
    memset(d3_hits, 0, sizeof d3_hits);
    memset(d3_audits, 0, sizeof d3_audits);
    memset(d3_fallbacks, 0, sizeof d3_fallbacks);
    iter = vpi_iterate(vpiModule, sdf_scope);
    while (iter && (item = vpi_scan(iter))) {
        const char *name = vpi_get_str(vpiName, item);
        d3_need(name && name[0], "empty instance name");
        if (d3_size == capacity) {
            capacity = capacity ? 2 * capacity : 1024;
            d3_table = realloc(d3_table, capacity * sizeof *d3_table);
            d3_need(d3_table != NULL, "instance table allocation");
        }
        d3_table[d3_size].name = malloc(strlen(name) + 1);
        d3_need(d3_table[d3_size].name != NULL, "name allocation");
        strcpy(d3_table[d3_size].name, name);
        d3_table[d3_size++].module = item;
    }
    if (d3_size) qsort(d3_table, d3_size, sizeof *d3_table, d3_order);
    for (i = 1; i < d3_size; i++)
        d3_need(d3_order(d3_table + i - 1, d3_table + i) < 0, "duplicate name");
}

static void d3_end(void)
{
    size_t i;
    FILE *record = fopen("lookup.tsv", "a");
    d3_need(record != NULL, "cannot open receipt");
    d3_need(fprintf(record, "%zu\t%zu\t%zu\t%zu\t%zu\t%zu\t%zu\n",
            d3_size, d3_hits[0], d3_hits[1], d3_audits[0], d3_audits[1],
            d3_fallbacks[0], d3_fallbacks[1]) > 0, "cannot write receipt");
    d3_need(fclose(record) == 0, "incomplete receipt");
    for (i = 0; i < d3_size; i++) free(d3_table[i].name);
    free(d3_table);
    d3_table = NULL;
    d3_size = 0;
}

static vpiHandle d3_name(vpiHandle parent, const char *name, int port)
{
    const struct d3_instance *hit = NULL;
    vpiHandle control;
    if (parent == sdf_scope && d3_size && name &&
        *name && !strpbrk(name, "\\. \t\n[]")) {
        struct d3_instance key;
        key.name = (char *)name;
        key.module = NULL;
        hit = bsearch(&key, d3_table, d3_size, sizeof *d3_table, d3_order);
    }
    if (hit) {
        /* Compare every lookup on small designs. Sample the original
         * implementation at a fixed stride on full designs. */
        size_t n = d3_hits[port]++;
        if (d3_size > 1024 && n % D3_AUDIT_STRIDE != 0)
            return hit->module;
        ++d3_audits[port];
    } else {
        ++d3_fallbacks[port];
    }
    control = port ? vpi_handle_by_name(name, parent) : find_scope(parent, name);
    if (hit) d3_need(control == hit->module, "different handle from original");
    return control;
}
