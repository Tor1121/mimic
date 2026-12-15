// Read back the actual specify delays after $sdf_annotate returns.
#include <stdio.h>
#include <vpi_user.h>

static PLI_INT32 audit(PLI_BYTE8 *unused) {
    (void)unused;
    vpiHandle top = vpi_handle_by_name("tb.user_project", NULL);
    FILE *file = fopen("paths.txt", "w");
    if (!top || !file) {
        vpi_printf("Cannot audit paths\n");
        vpi_control(vpiFinish, 1);
        return 0;
    }
    vpiHandle mods = vpi_iterate(vpiModule, top), mod;
    while (mods && (mod = vpi_scan(mods))) {
        vpiHandle paths = vpi_iterate(vpiModPath, mod), path;
        while (paths && (path = vpi_scan(paths))) {
            s_vpi_time time[2] = {0};
            s_vpi_delay delay = {.da = time, .no_of_delays = 2,
                                 .time_type = vpiScaledRealTime};
            vpi_get_delays(path, &delay);
            fprintf(file, "%s ", vpi_get_str(vpiName, mod));
            vpiHandle in = vpi_handle(vpiModPathIn, path);
            vpiHandle out = vpi_handle(vpiModPathOut, path);
            fprintf(file, "%s ", vpi_get_str(vpiName, vpi_handle(vpiExpr, in)));
            fprintf(file, "%s ", vpi_get_str(vpiName, vpi_handle(vpiExpr, out)));
            fprintf(file, "%.0f %.0f\n", time[0].real * 1000, time[1].real * 1000);
        }
    }
    fclose(file);
    return 0;
}

static void setup(void) {
    s_vpi_systf_data data = {.type = vpiSysTask, .tfname = "$audit", .calltf = audit};
    vpi_register_systf(&data);
}

void (*vlog_startup_routines[])(void) = {setup, NULL};
