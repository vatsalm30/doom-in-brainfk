/* bf2macho: compiles Brainfuck straight to an Apple Silicon (arm64) macOS
 * executable. It writes the ARM64 machine code, the Mach-O headers and the
 * ad-hoc code signature itself. No clang, no assembler, no linker needed.
 *
 * Build:   cc -O2 -o bf2macho bf2macho.c
 * Direct:  ./bf2macho calculator.bf calc && ./calc
 * C output:  ./bf2macho -C [-t MB] [-d data.dat] in.bf out.c   (for other compilers and targets, e.g. the web)
 * Fallback (if macOS refuses the direct file): emit assembly and let clang link it
 *          ./bf2macho -S calculator.bf calc.s && clang -o calc calc.s && ./calc
 *
 * Extra commands (everything else in the file is a comment):
 *   @   load:  the byte at address A goes into the cell 3 to the right of the pointer, where A is the 24 bit
 *       big endian number held in the 3 cells under the pointer (high byte first). The pointer does not move.
 *   $   store: the byte in the cell 3 to the right of the pointer is written to address A (same A).
 *       With -g an address outside the tape stops the program with a message; without -g it is undefined.
 *   =   copy:  the byte under the pointer is copied to the cell d places to the right (d negative: to the
 *       left). Write the distance in braces, =  alone means 1, ={-3} three cells left. d is -256..4095.
 *   #   shows the frame buffer (tape cells 0..12287, 64x64 RGB) by calling bf_present in the runtime.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sys/stat.h>

/* ---------- SHA-256 (the code signature stores a hash of every 4 KB page) ---------- */
static const uint32_t K[64] = {
 0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
 0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
 0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
 0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
 0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
 0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
 0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
 0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define ROR(x,n) (((x)>>(n))|((x)<<(32-(n))))

static void sha256(const uint8_t *d, size_t len, uint8_t out[32]) {
    uint32_t h[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
                     0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    size_t total = ((len + 8) / 64 + 1) * 64;
    uint8_t *m = calloc(total, 1);
    memcpy(m, d, len); m[len] = 0x80;
    uint64_t bits = (uint64_t)len * 8;
    for (int i = 0; i < 8; i++) m[total - 1 - i] = bits >> (8 * i);
    for (size_t o = 0; o < total; o += 64) {
        uint32_t W[64];
        for (int i = 0; i < 16; i++)
            W[i] = (uint32_t)m[o+4*i]<<24 | m[o+4*i+1]<<16 | m[o+4*i+2]<<8 | m[o+4*i+3];
        for (int i = 16; i < 64; i++) {
            uint32_t s0 = ROR(W[i-15],7) ^ ROR(W[i-15],18) ^ (W[i-15]>>3);
            uint32_t s1 = ROR(W[i-2],17) ^ ROR(W[i-2],19) ^ (W[i-2]>>10);
            W[i] = W[i-16] + s0 + W[i-7] + s1;
        }
        uint32_t a=h[0],b=h[1],c=h[2],dd=h[3],e=h[4],f=h[5],g=h[6],hh=h[7];
        for (int i = 0; i < 64; i++) {
            uint32_t t1 = hh + (ROR(e,6)^ROR(e,11)^ROR(e,25)) + ((e&f)^(~e&g)) + K[i] + W[i];
            uint32_t t2 = (ROR(a,2)^ROR(a,13)^ROR(a,22)) + ((a&b)^(a&c)^(b&c));
            hh=g; g=f; f=e; e=dd+t1; dd=c; c=b; b=a; a=t1+t2;
        }
        h[0]+=a; h[1]+=b; h[2]+=c; h[3]+=dd; h[4]+=e; h[5]+=f; h[6]+=g; h[7]+=hh;
    }
    for (int i = 0; i < 8; i++)
        for (int j = 0; j < 4; j++) out[4*i+j] = h[i] >> (24 - 8*j);
    free(m);
}

/* ---------- ARM64 code generation ----------
 * x19 = tape pointer, w9 = scratch. Macs use svc #0x80 with the syscall number in x16:
 * exit = 1, read = 3, write = 4. */
static uint32_t w[1 << 24];
static size_t nw = 1;               /* w[0] is reserved for the prologue */
static int uses_present = 0;
#define PRESENT_MARK 0xFFFFFFFFu
#define FINISH_MARK  0xFFFFFFFEu
#define IND_MARK     0xFFFFFFFCu    /* address range check for @ and $ (-g), expands to 4 instructions */
#define CHECK_MARK   0xFFFFFFFDu    /* pointer range check (-g), expands to 5 instructions */
static int uses_indirect = 0;       /* program uses @ or $ */
static int check_ptr = 0;           /* -g: stop with a clear message if the pointer leaves the tape */
static unsigned long tape_mb = 16;  /* -t MB: tape size (assembly mode); the OS only backs touched pages */
static const char *data_path = 0;   /* -d file: data file the runtime loads onto the tape at start */
static void emit(uint32_t x) { w[nw++] = x; }

static void flush_run(int op, int run) {
    if (!run) return;
    if (op == '+' || op == '-') {
        run %= 256;
        if (!run) return;
        emit(0x39400269);                                          /* ldrb w9, [x19]      */
        emit((op == '+' ? 0x11000129u : 0x51000129u) | run << 10); /* add/sub w9, w9, #n  */
        emit(0x39000269);                                          /* strb w9, [x19]      */
    } else {
        while (run > 0) {
            if (run > 4095) {                 /* add/sub x19, x19, #n, lsl #12: up to 16 MB in one instruction */
                int hi = run >> 12 > 4095 ? 4095 : run >> 12;
                emit((op == '>' ? 0x91400273u : 0xD1400273u) | hi << 10);
                run -= hi << 12;
            }
            int chunk = run > 4095 ? 4095 : run;
            if (chunk) emit((op == '>' ? 0x91000273u : 0xD1000273u) | chunk << 10); /* add/sub x19, x19, #n */
            run -= chunk;
        }
        if (check_ptr) { emit(CHECK_MARK); for (int i = 0; i < 4; i++) emit(0); }
    }
}

static void gen(FILE *in) {
    size_t stack[4096]; int sp = 0;
    int c, last = 0, run = 0;
    while ((c = fgetc(in)) != EOF) {
        if (c == '+' || c == '-' || c == '>' || c == '<') {
            if (c != last) { flush_run(last, run); run = 0; }
            int k = 1, d = fgetc(in);
            if (d == '{') {                   /* run length: >{300} means 300 times > */
                k = 0;
                while ((d = fgetc(in)) >= '0' && d <= '9') k = k * 10 + (d - '0');
            } else if (d != EOF) ungetc(d, in);
            last = c; run += k;
            continue;
        }
        if (!strchr(".,[]#@$=", c)) continue;
        flush_run(last, run); run = 0; last = 0;
        if (c == '=') {                       /* copy: cell at pointer -> cell at pointer + d, d is in {..}, default 1 */
            int d = 1, e = fgetc(in);
            if (e == '{') {
                int neg = 0, v = 0;
                e = fgetc(in);
                if (e == '-') { neg = 1; e = fgetc(in); }
                for (; e >= '0' && e <= '9'; e = fgetc(in)) v = v * 10 + (e - '0');
                d = neg ? -v : v;             /* e is now the closing } */
            } else if (e != EOF) ungetc(e, in);
            if (d < -256 || d > 4095) { fprintf(stderr, "=: distance %d is outside -256..4095\n", d); exit(1); }
            emit(0x39400269);                 /* ldrb w9, [x19]                       */
            emit(d >= 0 ? (0x39000269u | (uint32_t)d << 10)            /* strb w9, [x19, #d]   */
                        : (0x38000269u | (uint32_t)(d & 0x1FF) << 12)); /* sturb w9, [x19, #d]  */
            continue;
        }
        if (c == '@' || c == '$') {           /* indirect access, see the table in the header comment */
            uses_indirect = 1;
            emit(0x39400269);                 /* ldrb w9, [x19]          */
            emit(0x3940066A);                 /* ldrb w10, [x19, #1]     */
            emit(0x39400A6B);                 /* ldrb w11, [x19, #2]     */
            emit(0x53103D29);                 /* lsl w9, w9, #16         */
            emit(0x2A0A2129);                 /* orr w9, w9, w10, lsl #8 */
            emit(0x2A0B0129);                 /* orr w9, w9, w11         : w9 = address */
            if (check_ptr) { emit(IND_MARK); for (int i = 0; i < 3; i++) emit(0); }
            if (c == '@') {
                emit(0x38696ACA);             /* ldrb w10, [x22, x9]     */
                emit(0x39000E6A);             /* strb w10, [x19, #3]     */
            } else {
                emit(0x39400E6A);             /* ldrb w10, [x19, #3]     */
                emit(0x38296ACA);             /* strb w10, [x22, x9]     */
            }
        } else if (c == '#') {                /* show frame buffer */
            emit(PRESENT_MARK); emit(0); emit(0);   /* 3 words: it becomes 3 instructions */
            uses_present = 1;
        } else if (c == '.') {                /* write(1, x19, 1) */
            emit(0xD2800020);                 /* mov x0, #1   */
            emit(0xAA1303E1);                 /* mov x1, x19  */
            emit(0xD2800022);                 /* mov x2, #1   */
            emit(0xD2800090);                 /* mov x16, #4  */
            emit(0xD4001001);                 /* svc #0x80    */
        } else if (c == ',') {                /* read(0, x19, 1); cell = 0 on EOF */
            emit(0xD2800000);                 /* mov x0, #0   */
            emit(0xAA1303E1);                 /* mov x1, x19  */
            emit(0xD2800022);                 /* mov x2, #1   */
            emit(0xD2800070);                 /* mov x16, #3  */
            emit(0xD4001001);                 /* svc #0x80    */
            emit(0xB5000040);                 /* cbnz x0, +8  */
            emit(0x3900027F);                 /* strb wzr, [x19] */
        } else if (c == '[') {
            emit(0x39400269);                 /* ldrb w9, [x19] */
            emit(0x35000049);                 /* cbnz w9, +8 (enter the loop) */
            stack[sp++] = nw; emit(0x14000000); /* b <patched at ]>, long range */
        } else {
            if (sp == 0) { fprintf(stderr, "unmatched ]\n"); exit(1); }
            size_t open = stack[--sp];
            emit(0x39400269);                 /* ldrb w9, [x19] */
            emit(0x34000049);                 /* cbz w9, +8 (leave the loop) */
            size_t here = nw;
            emit(0x14000000 | ((uint32_t)((int)(open + 1 - here) & 0x3FFFFFF)));   /* b body, long range */
            w[open] |= (uint32_t)((int)(nw - open) & 0x3FFFFFF);                    /* skip the loop */
        }
    }
    flush_run(last, run);
    if (sp) { fprintf(stderr, "unmatched [\n"); exit(1); }
    if (uses_present) emit(FINISH_MARK);      /* keep the window open until closed */
    emit(0xD2800000);                         /* mov x0, #0  */
    emit(0xD2800030);                         /* mov x16, #1 */
    emit(0xD4001001);                         /* svc #0x80 (exit) */
}


/* ---------- C output (-C): for building the program with another compiler, e.g. Emscripten for the web ----------
 * The program becomes one function, int bf_step(void), written with gotos. Every # saves the pointer,
 * calls bf_present and returns 1, so one call runs the program up to the next frame; the next call
 * carries on from there. At the end of the program it returns 0. bf_init() loads the data file (-d). */
static void gen_c(FILE *in, FILE *out, unsigned long mb) {
    FILE *body = tmpfile();
    if (!body) { perror("tmpfile"); exit(1); }
    int stack[4096], sp = 0, nloop = 0, npres = 0;
    int c, last = 0, run = 0;
    #define FLUSH() do { if (run) { \
        if (last == '+' || last == '-') { if (run % 256) fprintf(body, "*p %c= %d;\n", last, run % 256); } \
        else fprintf(body, "p %c= %d;\n", last == '>' ? '+' : '-', run); } } while (0)
    while ((c = fgetc(in)) != EOF) {
        if (c == '+' || c == '-' || c == '>' || c == '<') {
            if (c != last) { FLUSH(); run = 0; }
            int k = 1, d = fgetc(in);
            if (d == '{') {
                k = 0;
                while ((d = fgetc(in)) >= '0' && d <= '9') k = k * 10 + (d - '0');
            } else if (d != EOF) ungetc(d, in);
            last = c; run += k;
            continue;
        }
        if (!strchr(".,[]#@$=", c)) continue;
        FLUSH(); run = 0; last = 0;
        if (c == '=') {
            int d = 1, e = fgetc(in);
            if (e == '{') {
                int neg = 0, v = 0;
                e = fgetc(in);
                if (e == '-') { neg = 1; e = fgetc(in); }
                for (; e >= '0' && e <= '9'; e = fgetc(in)) v = v * 10 + (e - '0');
                d = neg ? -v : v;
            } else if (e != EOF) ungetc(e, in);
            fprintf(body, "p[%d] = *p;\n", d);
        } else if (c == '@') fprintf(body, "p[3] = bf_tape[(size_t)p[0] << 16 | (size_t)p[1] << 8 | p[2]];\n");
        else if (c == '$') fprintf(body, "bf_tape[(size_t)p[0] << 16 | (size_t)p[1] << 8 | p[2]] = p[3];\n");
        else if (c == '#') {
            npres++;
            fprintf(body, "bf_present(bf_tape); bf_pos = (size_t)(p - bf_tape); bf_resume = %d; return 1;\nR%d:;\n", npres, npres);
        }
        else if (c == '.') fprintf(body, "putchar(*p);\n");
        else if (c == ',') fprintf(body, "{ int ch = getchar(); *p = ch == EOF ? 0 : (uint8_t)ch; }\n");
        else if (c == '[') { stack[sp++] = ++nloop; fprintf(body, "if (!*p) goto E%d;\nB%d:;\n", nloop, nloop); }
        else {
            if (sp == 0) { fprintf(stderr, "unmatched ]\n"); exit(1); }
            int id = stack[--sp];
            fprintf(body, "if (*p) goto B%d;\nE%d:;\n", id, id);
        }
    }
    FLUSH();
    if (sp) { fprintf(stderr, "unmatched [\n"); exit(1); }

    unsigned long long bytes = (unsigned long long)mb << 20;
    fprintf(out, "/* generated by bf2macho -C */\n#include <stdint.h>\n#include <stddef.h>\n#include <stdio.h>\n"
                 "void bf_present(uint8_t *tape);\nvoid bf_load(uint8_t *tape, const char *path);\n"
                 "uint64_t bf_tape_size = %lluULL;\nuint8_t bf_tape[%llu];\n"
                 "static size_t bf_pos;\nstatic int bf_resume;\n\n", bytes, bytes);
    fprintf(out, "void bf_init(void) {\n");
    if (data_path) fprintf(out, "    bf_load(bf_tape, \"%s\");\n", data_path);
    fprintf(out, "}\n\nint bf_step(void) {\n    uint8_t *p = bf_tape + bf_pos;\n    switch (bf_resume) {\n    case 0: break;\n");
    for (int i = 1; i <= npres; i++) fprintf(out, "    case %d: goto R%d;\n", i, i);
    fprintf(out, "    }\n");
    rewind(body);
    char buf[65536]; size_t n;
    while ((n = fread(buf, 1, sizeof buf, body)) > 0) fwrite(buf, 1, n, out);
    fprintf(out, "    bf_resume = 0; bf_pos = 0;\n    return 0;\n}\n");
    fclose(body);
}

/* ---------- Mach-O writer ---------- */
static uint8_t *img; static size_t pos;
static void le32(uint32_t v) { for (int i = 0; i < 4; i++) img[pos++] = v >> (8*i); }
static void le64(uint64_t v) { for (int i = 0; i < 8; i++) img[pos++] = v >> (8*i); }
static void be32(uint32_t v) { for (int i = 3; i >= 0; i--) img[pos++] = v >> (8*i); }
static void be64(uint64_t v) { for (int i = 7; i >= 0; i--) img[pos++] = v >> (8*i); }
static void name16(const char *s) { strncpy((char *)img + pos, s, 16); pos += 16; }
static void seg(const char *name, uint64_t vmaddr, uint64_t vmsize, uint64_t off,
                uint64_t fsize, uint32_t maxprot, uint32_t initprot, uint32_t nsects) {
    le32(0x19); le32(72 + 80 * nsects); name16(name);
    le64(vmaddr); le64(vmsize); le64(off); le64(fsize);
    le32(maxprot); le32(initprot); le32(nsects); le32(0);
}
#define ALIGN(x, a) (((x) + (a) - 1) / (a) * (a))

int main(int argc, char **argv) {
    int asm_mode = 0, c_mode = 0, ai = 1;
    for (; ai < argc && argv[ai][0] == '-' && argv[ai][1]; ai++) {
        if (!strcmp(argv[ai], "-S")) asm_mode = 1;
        else if (!strcmp(argv[ai], "-C")) c_mode = 1;
        else if (!strcmp(argv[ai], "-g")) check_ptr = 1;
        else if (!strcmp(argv[ai], "-t") && ai + 1 < argc) tape_mb = strtoul(argv[++ai], 0, 10);
        else if (!strcmp(argv[ai], "-d") && ai + 1 < argc) data_path = argv[++ai];
        else { fprintf(stderr, "unknown option %s\n", argv[ai]); return 1; }
    }
    if (argc - ai < 2 || tape_mb < 1 || tape_mb > 4096 || ((check_ptr || data_path || tape_mb != 16) && !asm_mode && !c_mode)) {
        fprintf(stderr, "usage: %s [-S] [-g] [-t MB] in.bf out\n"
                        "  -S      write arm64 assembly (needed for # graphics and for -g, -t)\n"
                        "  -C      write C instead (int bf_step(void), see bf_c_main.c), e.g. to build for the web\n"
                        "  -g      check the pointer on every move and stop with a message if it leaves the tape\n"
                        "  -t MB   tape size in megabytes (default 16)\n"
                        "  -d FILE data file (from mkassets.py) that is loaded onto the tape before the program starts\n", argv[0]);
        return 1;
    }
    FILE *in = fopen(argv[ai], "r");
    if (!in) { perror("open"); return 1; }
    if (c_mode) {
        FILE *o = fopen(argv[ai + 1], "w");
        if (!o) { perror("create"); return 1; }
        gen_c(in, o, tape_mb);
        fclose(o); fclose(in);
        return 0;
    }
    gen(in);
    fclose(in);

    if (asm_mode) {
        FILE *o = fopen(argv[ai + 1], "w");
        fprintf(o, ".text\n.globl _main\n.p2align 2\n_main:\n");
        fprintf(o, "    adrp x19, _tape@PAGE\n    add x19, x19, _tape@PAGEOFF\n");
        char dpath[4096] = "";
        if (data_path) {
            if (!realpath(data_path, dpath)) { perror(data_path); return 1; }
            if (strchr(dpath, '"') || strchr(dpath, '\\')) { fprintf(stderr, "bad character in the data file path\n"); return 1; }
        }
        if (uses_indirect)                    /* x22 = tape start, for @ and $ */
            fprintf(o, "    adrp x22, _tape@PAGE\n    add x22, x22, _tape@PAGEOFF\n");
        if (check_ptr)                        /* x20 = tape start, x21 = tape size */
            fprintf(o, "    adrp x20, _tape@PAGE\n    add x20, x20, _tape@PAGEOFF\n"
                       "    adrp x21, _bf_tape_size@PAGE\n    ldr x21, [x21, _bf_tape_size@PAGEOFF]\n");
        if (data_path)                        /* bf_load(tape, path) before the program runs */
            fprintf(o, "    mov x0, x19\n    adrp x1, Lbf_data@PAGE\n    add x1, x1, Lbf_data@PAGEOFF\n    bl _bf_load\n");
        for (size_t i = 1; i < nw; i++) {
            if (w[i] == PRESENT_MARK) {
                fprintf(o, "    adrp x0, _tape@PAGE\n    add x0, x0, _tape@PAGEOFF\n    bl _bf_present\n");
                i += 2;
            }
            else if (w[i] == CHECK_MARK) {    /* if (x19 - tape >= size) bf_trap(x19 - tape) */
                fprintf(o, "    .inst 0xCB14026A\n    .inst 0xEB15015F\n    .inst 0x54000063\n"
                           "    .inst 0xAA0A03E0\n    bl _bf_trap\n");
                i += 4;
            }
            else if (w[i] == IND_MARK) {      /* if (address >= size) bf_trap(address) */
                fprintf(o, "    .inst 0xEB15013F\n    .inst 0x54000063\n    .inst 0xAA0903E0\n    bl _bf_trap\n");
                i += 3;
            }
            else if (w[i] == FINISH_MARK)
                fprintf(o, "    bl _bf_finish\n");
            else
                fprintf(o, "    .inst 0x%08x\n", w[i]);
        }
        if (data_path) fprintf(o, ".section __TEXT,__cstring,cstring_literals\nLbf_data:\n    .asciz \"%s\"\n", dpath);
        unsigned long long bytes = (unsigned long long)tape_mb << 20;
        fprintf(o, ".section __DATA,__data\n.globl _bf_tape_size\n.p2align 3\n_bf_tape_size:\n    .quad %llu\n", bytes);
        fprintf(o, ".zerofill __DATA,__bss,_tape,%llu,4\n", bytes);
        fclose(o);
        return 0;
    }

    if (uses_present) { fprintf(stderr, "# needs the runtime: use -S and link bf_runtime.c\n"); return 1; }
    if (uses_indirect) { fprintf(stderr, "@ and $ need the assembly route: use -S\n"); return 1; }
    const uint64_t BASE = 0x100000000ULL, PAGE = 0x4000, TAPEVM = 0x10000;
    uint32_t sizeofcmds = 72 + (72 + 80) + 72 + 72 + 288 + 24 + 16;
    uint32_t code_off = ALIGN(32 + sizeofcmds, 16);
    uint32_t text_size = ALIGN(code_off + nw * 4, PAGE);
    uint32_t off = text_size - code_off;                 /* adr reaches +-1 MB */
    if (off >= 0x100000) { fprintf(stderr, "program too large for direct mode\n"); return 1; }
    w[0] = 0x10000000 | (off & 3) << 29 | ((off >> 2) & 0x7FFFF) << 5 | 19; /* adr x19, tape */

    uint32_t npages = text_size / 4096, ident_len = 6;   /* "a.out" + NUL */
    uint32_t cdlen = 88 + ident_len + npages * 32, siglen = 20 + cdlen;
    img = calloc(text_size + siglen, 1);

    /* Mach-O header */
    le32(0xfeedfacf); le32(0x0100000c); le32(0); le32(2);   /* arm64, EXECUTE */
    le32(7); le32(sizeofcmds); le32(0x200001); le32(0);     /* PIE | NOUNDEFS */

    seg("__PAGEZERO", 0, BASE, 0, 0, 0, 0, 0);
    seg("__TEXT", BASE, text_size, 0, text_size, 5, 5, 1);
    name16("__text"); name16("__TEXT");
    le64(BASE + code_off); le64((uint64_t)(nw * 4));
    le32(code_off); le32(2); le32(0); le32(0); le32(0x80000400); le32(0); le32(0); le32(0);
    seg("__DATA", BASE + text_size, TAPEVM, 0, 0, 3, 3, 0);
    seg("__LINKEDIT", BASE + text_size + TAPEVM, ALIGN(siglen, PAGE), text_size, siglen, 1, 1, 0);

    le32(0x5); le32(288); le32(6); le32(68);                /* LC_UNIXTHREAD, ARM_THREAD_STATE64 */
    for (int i = 0; i < 64; i++) le32(0);                   /* x0..x28, fp, lr, sp */
    le64(BASE + code_off);                                  /* pc */
    le32(0); le32(0);                                       /* cpsr, pad */
    le32(0x32); le32(24); le32(1); le32(0x000b0000); le32(0x000b0000); le32(0); /* LC_BUILD_VERSION */
    le32(0x1d); le32(16); le32(text_size); le32(siglen);    /* LC_CODE_SIGNATURE */

    pos = code_off;
    for (size_t i = 0; i < nw; i++) le32(w[i]);

    /* ad-hoc signature: SuperBlob holding one CodeDirectory */
    pos = text_size;
    be32(0xfade0cc0); be32(siglen); be32(1); be32(0); be32(20);
    be32(0xfade0c02); be32(cdlen); be32(0x20400); be32(0x20002);
    be32(88 + ident_len); be32(88); be32(0); be32(npages); be32(text_size);
    img[pos++] = 32; img[pos++] = 2; img[pos++] = 0; img[pos++] = 12;   /* sha256, 4 KB pages */
    be32(0); be32(0); be32(0); be32(0);
    be64(0); be64(0); be64(text_size); be64(1);
    memcpy(img + pos, "a.out", 6); pos += ident_len;
    for (uint32_t p = 0; p < npages; p++) { sha256(img + p * 4096, 4096, img + pos); pos += 32; }

    FILE *o = fopen(argv[ai + 1], "wb");
    if (!o) { perror("create"); return 1; }
    fwrite(img, 1, text_size + siglen, o);
    fclose(o);
    chmod(argv[ai + 1], 0755);
    printf("wrote %s (%u bytes)\n", argv[ai + 1], text_size + siglen);
    return 0;
}
