/* Host-only TilEm trace. Arguments: ROM, page (hex), comma-separated PCs
 * (hex), then one hexadecimal keypad scan code per argument. */
#include <stdio.h>
#include <stdlib.h>
#include <tilem.h>

static int snapshot(TilemCalc *calc, dword addr, void *unused) {
    (void)unused;
    const byte *ops = calc->mem + calc->hw.mem_ltop(calc, 0x8478);
    printf("%02x:%04x", calc->mempagemap[1], 0x4000 + (addr & 0x3fff));
    for (int reg = 0; reg < 6; reg++) {
        putchar(' ');
        for (int i = 0; i < 11; i++)
            printf("%02x", ops[11 * reg + i]);
    }
    const TilemZ80Regs *r = &calc->z80.r;
    printf(" %04x %04x %04x %04x %04x\n", r->af.w.l, r->bc.w.l,
           r->de.w.l, r->hl.w.l, r->sp.w.l);
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 5) return 2;
    FILE *rom = fopen(argv[1], "rb");
    TilemCalc *calc = tilem_calc_new(TILEM_CALC_TI84P);
    if (!rom || !calc || tilem_calc_load_state(calc, rom, NULL)) return 1;
    fclose(rom);
    tilem_calc_reset(calc);
    char *tail;
    long page = strtol(argv[2], &tail, 16);
    if (*tail || page < 1 || page > 0x3f || !*argv[3]) return 2;
    for (char *p = argv[3]; *p;) {
        char *end;
        long pc = strtol(p, &end, 16);
        if (pc < 0x4000 || pc >= 0x8000 || (*end && *end != ',')) return 2;
        dword addr = (page - 1) * 0x4000 + pc;
        tilem_z80_add_breakpoint(calc, TILEM_BREAK_MEM_EXEC | TILEM_BREAK_PHYSICAL,
                                 addr, addr, ~0u, snapshot, NULL);
        p = *end ? end + 1 : end;
    }
    tilem_z80_run_time(calc, 4000000, NULL);
    for (int i = 4; i < argc; i++) {
        long key = strtol(argv[i], &tail, 16);
        if (*tail || key < 1 || key > 0x38) return 2;
        tilem_keypad_press_key(calc, key);
        tilem_z80_run_time(calc, 180000, NULL);
        tilem_keypad_release_key(calc, key);
        tilem_z80_run_time(calc, key == 0x29 ? 3000000 : 450000, NULL);
    }
    for (int i = 0; i < 3; i++) tilem_z80_run_time(calc, 8000000, NULL);
    tilem_calc_free(calc);
    return 0;
}
