/* bf_runtime.c: support code linked into every compiled program (SDL2 version).
 *
 * The # command calls bf_present. It uses these tape cells:
 *   0..12287   64x64 frame buffer, R G B per pixel, row by row (shown in the window)
 *   12288      angle: the picture is turned clockwise by cell * 360 / 256 degrees
 *   12289..92  keys, written by the runtime on every #: up, down, left, right
 *              (1 while held, else 0). W A S D and the arrow keys both work.
 *   12293      x offset  } the picture is moved by these many pixels, as signed bytes
 *   12294      y offset  } (255 means -1), so a program just adds or subtracts
 *   12295      set to 1 once each time Use is pressed (E, F, Enter or the right mouse button)
 *   12296      set to 1 once each time Space or R is pressed (one shot, not repeating)
 *   12297      1 while Space or R or the left mouse button is held down (once the mouse is captured)
 *   12298      the weapon key 1 to 5 pressed since the last #, else 0 (one shot)
 *   12358      the program adds the damage it did to the player (red flash), 12359 adds 1 per pickup (gold flash)
 *   12320+id   the program writes 1 to play sound number id (see game/sounds.py); the runtime clears it
 *   12312      the program writes 1 or 2 here to ask for the next level (normal or secret exit); see change_level
 *   12313      set to 1 by the runtime after the next level was loaded (the program clears it)
 *   12299      difficulty 0..3, written once at the start when the data file has the marker DIFQ at 12300
 *   12362      1 for one tick when Tab (automap) was pressed
 *   12361      1 when the program should show the title screen and the skill menu (no difficulty argument)
 *
 * Indexed mode, for programs whose picture lives somewhere else on the tape:
 *   12304      MODE: 1 shows an indexed buffer instead of the RGB frame buffer
 *   12305,06   OFF: tape address of pixel (0, 0) of the buffer, high byte then low byte
 *   12307      COLSTART: first pixel column shown (the buffer is 320 pixels wide, one byte
 *              per pixel, each byte is a colour number)
 *   12310..    palette: colour number n has R, G, B at 12310 + 3 n .. + 2 (up to 33 colours)
 * Mouse: click in the window to capture the mouse (it is released when the window loses
 * focus). The runtime writes the horizontal movement since the last # to cell 12308 as a
 * signed byte.
 * Sized picture mode, for programs with a big tape (cells beyond 65535). The control block sits at
 * tape address 131072 (0x20000), numbers are big endian:
 *   +0      MODE2: 1 turns this mode on (it wins over indexed mode above)
 *   +1,+2   width in pixels        +3,+4  height in pixels (each 1..1024)
 *   +5..+7  tape address of pixel (0, 0), one byte per pixel (a colour number 0..255)
 *   +8,+9   pitch: tape distance from one picture row to the next
 *   +10..12 tape address of the palette: colour n has R, G, B at address + 3 n .. + 2 (256 colours)
 *   +13     LAYOUT: 0 = the picture is stored row by row (pixel (x, y) is at address + y * pitch + x),
 *           1 = column by column (pixel (x, y) is at address + x * pitch + y; pitch then is the
 *           distance from one picture column to the next). A wall renderer fills columns cheaply.
 *   +14     XSCALE: 0 or 1 = normal, 2 = every pixel is shown twice as wide (so an 80 column
 *           picture fills a 160 pixel wide window)
 * The window resizes to fit (zoom = 640 / width, or BF_SCALE). Keys, mouse and Space or R work
 * the same in every mode. If the control block points outside the tape, nothing is drawn.
 * The program runs at a fixed 60 # per second (BF_TICK_HZ), on any machine and any display.
 * Esc, the close button and Cmd+Q quit. When the program ends, bf_finish keeps the window
 * open until then. Set BF_SCALE=n in the environment to change the zoom (default 8). */
#include <SDL.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <unistd.h>
#ifdef __APPLE__
#include <crt_externs.h>
#endif
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#endif

#define BF_TICK_HZ 60                  /* game ticks per second (one # is one tick) */
#define W 64
#define H 64
#define ANGLE_CELL (W * H * 3)
#define KEY_CELL   (ANGLE_CELL + 1)
#define X_CELL     (ANGLE_CELL + 5)
#define Y_CELL     (ANGLE_CELL + 6)
#define NEW_CELL   (ANGLE_CELL + 8)
#define MODE_CELL  (ANGLE_CELL + 16)
#define OFF_CELL   (ANGLE_CELL + 17)      /* high byte, then low byte */
#define COL_CELL   (ANGLE_CELL + 19)
#define MOUSE_CELL (ANGLE_CELL + 20)
#define PAL_CELL   (ANGLE_CELL + 22)
#define PITCH      320
#define CTRL2      0x20000                /* sized picture control block, see above */

/* Tape size in bytes. Compiled programs define this symbol; the weak copy covers test programs. */
uint64_t bf_tape_size __attribute__((weak)) = 65536;

static SDL_Window *win;
static SDL_Renderer *ren;
static SDL_Texture *tex;
static int scale = 8;
static double angle;                /* degrees, clockwise */
static int off_x, off_y;            /* picture offset in frame buffer pixels */
static uint8_t held[4];             /* up, down, left, right */
static uint8_t pressed;             /* Space or R went down since the last #  */
static int mouse_dx, mouse_dy;      /* mouse movement since the last # */
static int fire_held, weapon_req, use_req, map_req;
static int menu_phase = 2;          /* 0 title screen, 1 skill menu, 2 playing */
static int menu_sel = 2;            /* highlighted skill 0..4 while the menu shows */
static int nav_up, nav_down;        /* arrow up / down pressed since the last # (menu navigation) */
static uint8_t rgb[W * H * 3];      /* indexed mode converts into this */
static int pw = W, ph = H;          /* size of the picture on show (pixels) */
static uint8_t *rgbbig;             /* sized mode converts into this */
static size_t rgbbig_cap;
static int warned;
static int dmg_count, bonus_count;   /* screen flashes: damage taken (x100, falls 58 a tick), pickups (falls 1.7 a tick) */
static int flash_red, flash_gold;    /* palette tint levels this tick: red 0..8, gold 0..3 */
static unsigned frames_total, frames_sec;   /* frame counter */
static Uint32 sec_start;

/* called by compiled programs built with -g when the pointer leaves the tape */
void bf_trap(int64_t off) {
    fprintf(stderr, "Brainfuck error: the pointer left the tape (cell %lld, tape has %llu cells)\n",
            (long long)off, (unsigned long long)bf_tape_size);
    exit(1);
}

static void draw(void) {
    SDL_Rect dst = {off_x * scale, off_y * scale, pw * scale, ph * scale};
    SDL_RenderClear(ren);
    SDL_RenderCopyEx(ren, tex, NULL, &dst, angle, NULL, SDL_FLIP_NONE);
    if (menu_phase == 1) {                 /* highlight the chosen skill (items sit at y 63 + 16 i of 200, x 20 to 300 of 320) */
        SDL_Rect bar = {dst.x + dst.w * 20 / 320, dst.y + dst.h * (62 + 16 * menu_sel) / 200,
                        dst.w * 280 / 320, dst.h * 16 / 200};
        SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(ren, 255, 200, 40, 90);
        SDL_RenderFillRect(ren, &bar);
        SDL_SetRenderDrawColor(ren, 255, 220, 80, 255);
        SDL_RenderDrawRect(ren, &bar);
    }
    SDL_RenderPresent(ren);
}

static void setup(void) {
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        fprintf(stderr, "SDL_Init: %s\n", SDL_GetError());
        exit(1);
    }
    const char *e = getenv("BF_SCALE");
    if (e) scale = atoi(e);
    if (scale < 1) scale = 1;
    if (scale > 32) scale = 32;
    win = SDL_CreateWindow("Brainfuck", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                           W * scale, H * scale, SDL_WINDOW_SHOWN);
    ren = SDL_CreateRenderer(win, -1, 0);
    if (!win || !ren) {
        fprintf(stderr, "SDL window: %s\n", SDL_GetError());
        exit(1);
    }
    tex = SDL_CreateTexture(ren, SDL_PIXELFORMAT_RGB24, SDL_TEXTUREACCESS_STREAMING, W, H);
#ifdef __EMSCRIPTEN__
    SDL_EventState(SDL_KEYDOWN, SDL_IGNORE); SDL_EventState(SDL_KEYUP, SDL_IGNORE);   /* keys come from bf_web_key */
#endif
}

/* change the size of the picture: new texture, new window size */
static void set_size(int w, int h) {
    if (w == pw && h == ph && tex) return;
    pw = w; ph = h;
    if (tex) SDL_DestroyTexture(tex);
    tex = SDL_CreateTexture(ren, SDL_PIXELFORMAT_RGB24, SDL_TEXTUREACCESS_STREAMING, pw, ph);
    if (!getenv("BF_SCALE")) scale = (pw == W && ph == H) ? 8 : pw >= 64 ? 640 / pw : 8;
    if (scale < 1) scale = 1;
    if (scale > 16) scale = 16;
    SDL_SetWindowSize(win, pw * scale, ph * scale);
}

static uint64_t be(const uint8_t *t, int n) {
    uint64_t v = 0;
    for (int i = 0; i < n; i++) v = v * 256 + t[i];
    return v;
}

/* Difficulty 0..3: the first argument (./game 2), else the program asks in its skill menu (cell 12361 = 1 tells it to show the
 * title screen and the menu), BF_NOMENU=1 or a difficulty argument skip them, the default difficulty is 2. */
static int menu_wanted;
static int ask_difficulty(void) {
    int d = -1;
    menu_wanted = getenv("BF_NOMENU") == NULL;
#ifdef __EMSCRIPTEN__
    /* in the browser: the page address ?d=0..3 starts at once, else the menu */
    d = emscripten_run_script_int("(function(){var v=new URLSearchParams(location.search).get('d');"
                                  "return v!==null&&/^[0-3]$/.test(v)?parseInt(v):-1;})()");
    if (d >= 0) menu_wanted = 0;
    return d >= 0 ? d : 2;
#endif
#ifdef __APPLE__
    int argc = *_NSGetArgc();
    char **argv = *_NSGetArgv();
    if (argc > 1 && argv[1][0] >= '0' && argv[1][0] <= '3') { d = argv[1][0] - '0'; menu_wanted = 0; }
#endif
    return d < 0 ? 2 : d;
}

/* Load a data file onto the tape: "BFD1", then records of (address, length, bytes), numbers are
 * 4 byte big endian. Called at the start of programs compiled with -d. */
static void load_records(uint8_t *tape, const char *path) {
    FILE *f = fopen(path, "rb");
    uint8_t h[8];
    if (!f) { fprintf(stderr, "Brainfuck: cannot open the data file %s\n", path); exit(1); }
    if (fread(h, 1, 4, f) != 4 || h[0] != 'B' || h[1] != 'F' || h[2] != 'D' || h[3] != '1') {
        fprintf(stderr, "Brainfuck: %s is not a data file\n", path); exit(1);
    }
    size_t n;
    while ((n = fread(h, 1, 8, f)) > 0) {
        uint64_t addr = be(h, 4), len = be(h + 4, 4);
        if (n != 8 || addr + len > bf_tape_size || fread(tape + addr, 1, len, f) != len) {
            fprintf(stderr, "Brainfuck: the data file %s does not fit the tape (tape has %llu cells, "
                    "use bf2macho -t to make it bigger)\n", path, (unsigned long long)bf_tape_size);
            exit(1);
        }
    }
    fclose(f);
}

/* Levels. Next to the data file NAME.dat there can be NAME.levels (the number of levels, then for each level the one that
 * follows its normal exit, then the one that follows its secret exit) and NAME.L<k>.lvl, the changes to the tape that
 * make level k (same record format). The program asks for the next level by writing 1 (normal exit) or 2 (secret exit)
 * into cell 12312; after the swap the runtime sets cell 12313 to 1 so that the program starts the level. */
static char data_base[4096];
static int n_levels, level_cur;
static uint8_t next_normal[256], next_secret[256];

static void read_levels(const char *path) {
    snprintf(data_base, sizeof data_base, "%s", path);
    char *dot = strrchr(data_base, '.');
    if (dot) *dot = 0;
    char name[4200];
    snprintf(name, sizeof name, "%s.levels", data_base);
    FILE *f = fopen(name, "r");
    if (!f) return;
    int n = 0, v;
    if (fscanf(f, "%d", &n) != 1 || n < 1 || n > 255) { fclose(f); return; }
    for (int i = 0; i < n; i++) { if (fscanf(f, "%d", &v) != 1) { fclose(f); return; } next_normal[i] = (uint8_t)v; }
    for (int i = 0; i < n; i++) { if (fscanf(f, "%d", &v) != 1) { fclose(f); return; } next_secret[i] = (uint8_t)v; }
    fclose(f);
    n_levels = n;
}

static void music_play(int idx);
static void change_level(uint8_t *tape, int kind) {
    if (n_levels > 0) {
        int next = (kind == 2 ? next_secret : next_normal)[level_cur];
        char name[4300];
        snprintf(name, sizeof name, "%s.L%d.lvl", data_base, next);
        load_records(tape, name);
        level_cur = next;
        music_play(level_cur);
        fprintf(stderr, "Brainfuck: level %d of %d\n", level_cur + 1, n_levels);
    }
    tape[12313] = 1;
}

#define MIX_RATE 22050
static SDL_AudioDeviceID audio_dev;
static void music_play(int idx);
static void open_audio(void);

/* ---------- music ----------
 * NAME.mus (mkmusic.py) holds the tunes as Doom's MUS lumps: one per level, then the intermission and title tunes. A small
 * software synthesizer plays them: every note is an oscillator whose waveform and envelope follow the General MIDI family
 * of the instrument (piano, guitar, bass, strings, brass ...), channel 15 is drums made of noise and sine sweeps. It is
 * not Doom's FM sound, but the tunes are recognisable. BF_NOMUSIC=1 turns the music off. */
#define MUS_TICKS 140.0
#define MUS_VOICES 24
#define MUS_GAIN 0.3
static uint8_t *mus_tune[64]; static uint32_t mus_len[64]; static int n_tunes;
static const uint8_t *mus_score; static uint32_t mus_pos, mus_end, mus_start;
static double mus_wait; static int mus_on, mus_loop = 1;
static uint8_t mus_prog[16], mus_cvol[16], mus_lastvel[16];
typedef struct { int on, ch, note, rel; double ph, freq, env, vol, age, sweep; int wave; double att, dec, sus, relk; uint32_t noise; } MVoice;
static MVoice mv[MUS_VOICES];
static uint32_t mus_rng = 12345;

static double mrand(void) { mus_rng = mus_rng * 1664525u + 1013904223u; return ((mus_rng >> 9) / 4194304.0) - 1.0; }

/* wave 0 sine, 1 triangle, 2 saw, 3 square, 4 noise */
static void mus_instrument(MVoice *v, int prog, int perc, int note) {
    v->att = 0.004; v->dec = 0.9999; v->sus = 1.0; v->relk = 0.9985; v->sweep = 0;
    if (perc) {
        v->wave = 4; v->att = 0.001; v->sus = 0; v->relk = 0.99;
        if (note == 35 || note == 36) { v->wave = 0; v->freq = 55; v->sweep = 0.99985; v->dec = 0.99985; }
        else if (note == 38 || note == 40) { v->wave = 4; v->dec = 0.9994; }
        else if (note == 42 || note == 44) { v->wave = 4; v->dec = 0.9965; }
        else if (note == 46 || note == 49 || note == 57) { v->wave = 4; v->dec = 0.9998; }
        else if (note >= 41 && note <= 50) { v->wave = 0; v->freq = 80 + (note - 41) * 14; v->sweep = 0.9999; v->dec = 0.9997; }
        else { v->wave = 4; v->dec = 0.998; }
        return;
    }
    int fam = prog / 8;
    switch (fam) {
    case 0: v->wave = 1; v->dec = 0.99993; v->sus = 0.0; break;                        /* piano */
    case 1: v->wave = 0; v->dec = 0.99985; v->sus = 0.0; break;                        /* chromatic percussion */
    case 2: v->wave = 3; v->sus = 0.55; v->dec = 0.9998; break;                        /* organ */
    case 3: v->wave = 2; if (prog >= 28) { v->sus = 0.7; v->dec = 0.99995; } else { v->dec = 0.99992; v->sus = 0.0; } break; /* guitar */
    case 4: v->wave = 1; v->dec = 0.99994; v->sus = 0.0; break;                        /* bass */
    case 5: case 6: v->wave = 2; v->att = 0.06; v->sus = 0.7; v->dec = 0.9999; break;  /* strings, ensemble */
    case 7: case 8: v->wave = 2; v->att = 0.02; v->sus = 0.8; v->dec = 0.9999; break;  /* brass, reed */
    case 9: v->wave = 0; v->att = 0.03; v->sus = 0.8; break;                           /* pipe */
    case 10: v->wave = 3; v->sus = 0.7; v->dec = 0.9999; break;                        /* synth lead */
    case 11: v->wave = 2; v->att = 0.1; v->sus = 0.6; v->dec = 0.9999; break;          /* synth pad */
    default: v->wave = 1; v->dec = 0.9999; v->sus = 0.2; break;
    }
}

static void mus_note_on(int ch, int note, int vel) {
    int slot = 0; double oldest = -1;
    for (int i = 0; i < MUS_VOICES; i++) {
        if (!mv[i].on) { slot = i; oldest = 1e18; break; }
        if (mv[i].age > oldest) { oldest = mv[i].age; slot = i; }
    }
    MVoice *v = &mv[slot];
    memset(v, 0, sizeof *v);
    v->on = 1; v->ch = ch; v->note = note; v->env = 0; v->vol = vel / 127.0;
    v->freq = 440.0 * pow(2.0, (note - 69) / 12.0);
    mus_instrument(v, mus_prog[ch], ch == 15, note);
}

static void mus_note_off(int ch, int note) {
    for (int i = 0; i < MUS_VOICES; i++)
        if (mv[i].on && mv[i].ch == ch && mv[i].note == note && !mv[i].rel) mv[i].rel = 1;
}

/* read events up to the next delay */
static void mus_step(void) {
    for (;;) {
        if (mus_pos >= mus_end) { if (mus_loop) mus_pos = mus_start; else { mus_on = 0; return; } }
        uint8_t b = mus_score[mus_pos++];
        int last = b & 0x80, type = (b >> 4) & 7, ch = b & 15;
        if (type == 0) { mus_note_off(ch, mus_score[mus_pos++] & 127); }
        else if (type == 1) {
            uint8_t n = mus_score[mus_pos++];
            if (n & 0x80) mus_lastvel[ch] = mus_score[mus_pos++] & 127;
            mus_note_on(ch, n & 127, mus_lastvel[ch]);
        }
        else if (type == 2) mus_pos++;
        else if (type == 3) mus_pos++;
        else if (type == 4) {
            int c = mus_score[mus_pos++], val = mus_score[mus_pos++];
            if (c == 0) mus_prog[ch] = (uint8_t)val; else if (c == 3) mus_cvol[ch] = (uint8_t)val;
        }
        else if (type == 6) { if (mus_loop) { mus_pos = mus_start; for (int i = 0; i < MUS_VOICES; i++) mv[i].on = 0; } else { mus_on = 0; return; } }
        if (last) {
            double d = 0; uint8_t c;
            do { c = mus_score[mus_pos++]; d = d * 128 + (c & 127); } while (c & 0x80);
            mus_wait += d;
            return;
        }
    }
}

static double music_sample(void) {
    if (!mus_on) return 0;
    mus_wait -= MUS_TICKS / MIX_RATE;
    while (mus_wait <= 0 && mus_on) mus_step();
    double sum = 0;
    for (int i = 0; i < MUS_VOICES; i++) {
        MVoice *v = &mv[i];
        if (!v->on) continue;
        v->age++;
        if (v->sweep) { v->freq *= v->sweep; if (v->freq < 40) v->freq = 40; }
        v->ph += v->freq / MIX_RATE; if (v->ph >= 1) v->ph -= 1;
        double o;
        switch (v->wave) {
        case 0: o = sin(6.283185307 * v->ph); break;
        case 1: o = v->ph < 0.5 ? 4 * v->ph - 1 : 3 - 4 * v->ph; break;
        case 2: o = 2 * v->ph - 1; break;
        case 3: o = v->ph < 0.5 ? 0.6 : -0.6; break;
        default: o = mrand(); break;
        }
        if (v->rel) { v->env *= v->relk; if (v->env < 0.0005) { v->on = 0; continue; } }
        else if (v->age < v->att * MIX_RATE) v->env = v->age / (v->att * MIX_RATE);
        else { v->env = v->sus + (v->env - v->sus) * v->dec; if (v->env < v->sus) v->env = v->sus; if (v->env < 0.0005 && v->sus == 0) { v->on = 0; continue; } }
        double cv = mus_cvol[v->ch] / 127.0;
        sum += o * v->env * v->vol * cv * 0.35;
    }
    return sum * MUS_GAIN * 32767;
}

static void music_play(int idx) {
    if (idx < 0 || idx >= n_tunes || mus_len[idx] < 16) { mus_on = 0; return; }
    const uint8_t *m = mus_tune[idx];
    if (memcmp(m, "MUS\x1a", 4)) { mus_on = 0; return; }
    uint32_t len = m[4] | m[5] << 8, start = m[6] | m[7] << 8;
    if (audio_dev) SDL_LockAudioDevice(audio_dev);
    mus_score = m; mus_start = mus_pos = start; mus_end = start + len;
    if (mus_end > mus_len[idx]) mus_end = mus_len[idx];
    for (int i = 0; i < MUS_VOICES; i++) mv[i].on = 0;
    for (int c = 0; c < 16; c++) { mus_prog[c] = 0; mus_cvol[c] = 100; mus_lastvel[c] = 100; }
    mus_wait = 0; mus_on = 1;
    if (audio_dev) SDL_UnlockAudioDevice(audio_dev);
}

static void load_music(const char *base) {
    if (getenv("BF_NOMUSIC")) return;
    char name[4200];
    snprintf(name, sizeof name, "%s.mus", base);
    FILE *f = fopen(name, "rb");
    if (!f) return;
    uint8_t h[5];
    if (fread(h, 1, 5, f) != 5 || memcmp(h, "BFM1", 4)) { fclose(f); return; }
    int n = h[4];
    for (int i = 0; i < n && i < 64; i++) {
        uint8_t l[4];
        if (fread(l, 1, 4, f) != 4) break;
        uint32_t len = (uint32_t)be(l, 4);
        mus_tune[i] = malloc(len + 1);
        if (!mus_tune[i] || fread(mus_tune[i], 1, len, f) != len) break;
        mus_len[i] = len; n_tunes = i + 1;
    }
    fclose(f);
}

/* test aid: BF_MUSICDUMP=file.wav BF_MUSIC_TUNE=n renders 30 seconds of tune n to a WAV file and prints its loudness */
static void music_dump(const char *path) {
    int tune = getenv("BF_MUSIC_TUNE") ? atoi(getenv("BF_MUSIC_TUNE")) : 0;
    music_play(tune);
    int n = MIX_RATE * 30;
    int16_t *pcm = malloc(sizeof(int16_t) * (size_t)n);
    double peak = 0, sq = 0;
    for (int i = 0; i < n; i++) {
        double v = music_sample();
        if (v > 32767) v = 32767; if (v < -32768) v = -32768;
        pcm[i] = (int16_t)v; peak = fmax(peak, fabs(v)); sq += v * v;
    }
    FILE *f = fopen(path, "wb");
    if (f) {
        uint32_t data = (uint32_t)n * 2, rate = MIX_RATE, br = MIX_RATE * 2, riff = 36 + data;
        uint16_t one = 1, bits = 16, align = 2, fmt = 1; uint32_t sixteen = 16;
        fwrite("RIFF", 1, 4, f); fwrite(&riff, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f); fwrite(&sixteen, 4, 1, f);
        fwrite(&fmt, 2, 1, f); fwrite(&one, 2, 1, f); fwrite(&rate, 4, 1, f); fwrite(&br, 4, 1, f);
        fwrite(&align, 2, 1, f); fwrite(&bits, 2, 1, f); fwrite("data", 1, 4, f); fwrite(&data, 4, 1, f); fwrite(pcm, 2, (size_t)n, f);
        fclose(f);
    }
    fprintf(stderr, "Brainfuck: tune %d, 30 s, peak %.0f, rms %.0f\n", tune, peak, sqrt(sq / n));
    exit(0);
}

/* ---------- sound ----------
 * NAME.snd (made by mksounds.py) next to the data file holds the sound effects. The program flags an event by writing 1
 * into tape cell SND_CELL + id; each # the runtime plays the flagged sounds and clears the cells. Eight voices are
 * mixed in a callback at 22050 Hz. BF_NOSOUND=1 turns sound off, BF_SOUNDLOG=1 prints every event. */
#define SND_CELL 12320
#define SND_MAX 48
#define VOICES 8
static int16_t *snd_pcm[SND_MAX];
static int snd_len[SND_MAX], n_snds, snd_log;
static struct { int id, pos; } voice[VOICES];

static void audio_cb(void *ud, Uint8 *stream, int len) {
    (void)ud;
    int16_t *o = (int16_t *)stream;
    int n = len / 2;
    for (int i = 0; i < n; i++) {
        int sum = 0;
        for (int v = 0; v < VOICES; v++)
            if (voice[v].id) {
                sum += snd_pcm[voice[v].id][voice[v].pos];
                if (++voice[v].pos >= snd_len[voice[v].id]) voice[v].id = 0;
            }
        sum += (int)music_sample();
        o[i] = (int16_t)(sum > 32767 ? 32767 : sum < -32768 ? -32768 : sum);
    }
}

static void load_sounds(const char *base) {
    if (getenv("BF_NOSOUND")) return;
    snd_log = getenv("BF_SOUNDLOG") != NULL;
    char name[4200];
    snprintf(name, sizeof name, "%s.snd", base);
    FILE *f = fopen(name, "rb");
    if (!f) return;
    uint8_t h[6];
    if (fread(h, 1, 4, f) != 4 || memcmp(h, "BFS1", 4)) { fclose(f); return; }
    for (int id = 0; id < SND_MAX; id++) {
        if (fread(h, 1, 6, f) != 6) break;
        int rate = h[0] * 256 + h[1];
        uint32_t len = (uint32_t)be(h + 2, 4);
        uint8_t *raw = malloc(len + 1);
        if (!raw || fread(raw, 1, len, f) != len) { free(raw); break; }
        if (rate > 0 && len > 1) {                                /* unsigned 8 bit at rate -> signed 16 bit at MIX_RATE */
            int n = (int)((uint64_t)len * MIX_RATE / rate);
            int16_t *pcm = malloc(sizeof(int16_t) * (size_t)n);
            for (int i = 0; i < n; i++) {
                double x = (double)i * rate / MIX_RATE;
                int a = (int)x, b = a + 1 < (int)len ? a + 1 : a;
                double v = raw[a] + (raw[b] - raw[a]) * (x - a);
                pcm[i] = (int16_t)((v - 128.0) * 160.0);
            }
            snd_pcm[id] = pcm; snd_len[id] = n;
        }
        free(raw);
        n_snds = id + 1;
    }
    fclose(f);
    if (n_snds > 0) open_audio();
}

static void open_audio(void) {
    if (audio_dev) return;
    if (SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) { fprintf(stderr, "Brainfuck: no sound (%s)\n", SDL_GetError()); n_snds = 0; n_tunes = 0; return; }
    SDL_AudioSpec want = {0}, have;
    want.freq = MIX_RATE; want.format = AUDIO_S16SYS; want.channels = 1; want.samples = 512; want.callback = audio_cb;
    audio_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, 0);
    if (!audio_dev) { fprintf(stderr, "Brainfuck: no sound (%s)\n", SDL_GetError()); n_snds = 0; n_tunes = 0; return; }
    SDL_PauseAudioDevice(audio_dev, 0);
}

static void play_sound(int id) {
    if (snd_log) fprintf(stderr, "Brainfuck: sound %d\n", id);
    if (!audio_dev || id <= 0 || id >= n_snds || !snd_pcm[id]) return;
    SDL_LockAudioDevice(audio_dev);
    int slot = 0;
    for (int v = 0; v < VOICES; v++) {
        if (voice[v].id == id) { slot = v; break; }                    /* the same sound starts over */
        if (!voice[v].id) slot = v;
    }
    voice[slot].id = id; voice[slot].pos = 0;
    SDL_UnlockAudioDevice(audio_dev);
}

static void sound_events(uint8_t *tape) {
    if (n_snds == 0 && !snd_log) return;
    for (int id = 1; id < SND_MAX && bf_tape_size > (uint64_t)SND_CELL + id; id++)
        if (tape[SND_CELL + id]) { tape[SND_CELL + id] = 0; play_sound(id); }
}


void bf_load(uint8_t *tape, const char *path) {
    load_records(tape, path);
    read_levels(path);
    {
        char base[4096];
        snprintf(base, sizeof base, "%s", path);
        char *dot = strrchr(base, '.');
        if (dot) *dot = 0;
        load_sounds(base);
        load_music(base);
        if (getenv("BF_MUSICDUMP")) music_dump(getenv("BF_MUSICDUMP"));
        if (n_tunes > 0) { open_audio(); music_play(level_cur); }
    }
    if (bf_tape_size > 12304 && tape[12300] == 'D' && tape[12301] == 'I' && tape[12302] == 'F' && tape[12303] == 'Q')
        tape[12299] = (uint8_t)ask_difficulty();
    if (bf_tape_size > 12361) tape[12361] = (uint8_t)menu_wanted;
    menu_phase = menu_wanted ? 0 : 2;
}


static int present_sized(uint8_t *tape) {      /* returns 1 if it drew the picture */
    const uint8_t *c = tape + CTRL2;
    int w = (int)be(c + 1, 2), h = (int)be(c + 3, 2);
    uint64_t addr = be(c + 5, 3), pitch = be(c + 8, 2), pal = be(c + 10, 3);
    int cols = c[13] == 1, xs = c[14] == 2 ? 2 : 1;
    uint64_t last = cols ? addr + (uint64_t)(w - 1) * pitch + h : addr + (uint64_t)(h - 1) * pitch + w;
    if (w < 1 || h < 1 || w > 1024 || h > 1024 || last > bf_tape_size || pal + 768 > bf_tape_size) {
        if (!warned) fprintf(stderr, "Brainfuck: the picture control block at %d is not valid, nothing drawn\n", CTRL2);
        warned = 1;
        return 0;
    }
    int sw = w * xs;
    set_size(sw, h);
    size_t need = (size_t)sw * h * 3;
    if (need > rgbbig_cap) { rgbbig = realloc(rgbbig, need); rgbbig_cap = need; }
    uint8_t tinted[768];
    const uint8_t *pl = tape + pal;
    if (flash_red || flash_gold) {              /* blend the palette towards red (hurt) or gold (pickup), like Doom's */
        int lvl = flash_red ? flash_red : flash_gold;
        double a = flash_red ? lvl * 0.1 : lvl * 0.065;
        int tr = flash_red ? 255 : 215, tg = flash_red ? 0 : 186, tb = flash_red ? 0 : 69;
        for (int i = 0; i < 256; i++) {
            tinted[3 * i] = (uint8_t)(pl[3 * i] + (tr - pl[3 * i]) * a);
            tinted[3 * i + 1] = (uint8_t)(pl[3 * i + 1] + (tg - pl[3 * i + 1]) * a);
            tinted[3 * i + 2] = (uint8_t)(pl[3 * i + 2] + (tb - pl[3 * i + 2]) * a);
        }
        pl = tinted;
    }
    for (int r = 0; r < h; r++) {
        uint8_t *o = rgbbig + (size_t)r * sw * 3;
        for (int x = 0; x < w; x++) {
            uint8_t v = cols ? tape[addr + (uint64_t)x * pitch + r] : tape[addr + (uint64_t)r * pitch + x];
            const uint8_t *q = pl + 3 * v;
            for (int k = 0; k < xs; k++, o += 3) { o[0] = q[0]; o[1] = q[1]; o[2] = q[2]; }
        }
    }
    SDL_UpdateTexture(tex, NULL, rgbbig, sw * 3);
    return 1;
}

static int key_index(SDL_Scancode sc) {
    switch (sc) {
    case SDL_SCANCODE_W: case SDL_SCANCODE_UP:    return 0;
    case SDL_SCANCODE_S: case SDL_SCANCODE_DOWN:  return 1;
    case SDL_SCANCODE_A: case SDL_SCANCODE_LEFT:  return 2;
    case SDL_SCANCODE_D: case SDL_SCANCODE_RIGHT: return 3;
    default: return -1;
    }
}

/* handle one event; closing the window or pressing Esc ends the program */
static void handle(const SDL_Event *ev) {
    if (ev->type == SDL_QUIT) exit(0);
    if (ev->type == SDL_WINDOWEVENT) {
        if (ev->window.event == SDL_WINDOWEVENT_EXPOSED) draw();
        if (ev->window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
            for (int i = 0; i < 4; i++) held[i] = 0;
            fire_held = 0;
            SDL_SetRelativeMouseMode(SDL_FALSE);
        }
    }
    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_RIGHT && SDL_GetRelativeMouseMode()) use_req = 1;
    if (ev->type == SDL_MOUSEBUTTONDOWN) {
        if (SDL_GetRelativeMouseMode() && ev->button.button == SDL_BUTTON_LEFT) { pressed = 1; fire_held = 1; }
        SDL_SetRelativeMouseMode(SDL_TRUE);
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ev->button.button == SDL_BUTTON_LEFT) fire_held = 0;
    if (ev->type == SDL_MOUSEMOTION && SDL_GetRelativeMouseMode()) {
        mouse_dx += ev->motion.xrel; mouse_dy += ev->motion.yrel;
    }
    if (ev->type == SDL_KEYDOWN || ev->type == SDL_KEYUP) {
        if (ev->type == SDL_KEYDOWN && ev->key.keysym.scancode == SDL_SCANCODE_ESCAPE) exit(0);
        if (ev->type == SDL_KEYDOWN && !ev->key.repeat &&
            (ev->key.keysym.scancode == SDL_SCANCODE_SPACE || ev->key.keysym.scancode == SDL_SCANCODE_R))
            pressed = 1;
        if (ev->key.keysym.scancode == SDL_SCANCODE_SPACE || ev->key.keysym.scancode == SDL_SCANCODE_R) fire_held = (ev->type == SDL_KEYDOWN);
        if (ev->type == SDL_KEYDOWN && !ev->key.repeat &&
            (ev->key.keysym.scancode == SDL_SCANCODE_E || ev->key.keysym.scancode == SDL_SCANCODE_F ||
             ev->key.keysym.scancode == SDL_SCANCODE_RETURN))
            use_req = 1;
        if (ev->type == SDL_KEYDOWN && !ev->key.repeat) {
            SDL_Scancode sc = ev->key.keysym.scancode;
            if (sc == SDL_SCANCODE_UP || sc == SDL_SCANCODE_W) nav_up = 1;
            if (sc == SDL_SCANCODE_DOWN || sc == SDL_SCANCODE_S) nav_down = 1;
        }
        if (ev->type == SDL_KEYDOWN && ev->key.keysym.scancode == SDL_SCANCODE_1) weapon_req = 1;
        if (ev->type == SDL_KEYDOWN && ev->key.keysym.scancode == SDL_SCANCODE_2) weapon_req = 2;
        if (ev->type == SDL_KEYDOWN && ev->key.keysym.scancode == SDL_SCANCODE_3) weapon_req = 3;
        if (ev->type == SDL_KEYDOWN && !ev->key.repeat && ev->key.keysym.scancode == SDL_SCANCODE_TAB) map_req = 1;
        if (ev->type == SDL_KEYDOWN && ev->key.keysym.scancode == SDL_SCANCODE_4) weapon_req = 4;
        if (ev->type == SDL_KEYDOWN && ev->key.keysym.scancode == SDL_SCANCODE_5) weapon_req = 5;
        int k = key_index(ev->key.keysym.scancode);
        if (k >= 0) held[k] = (ev->type == SDL_KEYDOWN);
    }
}

#ifdef __EMSCRIPTEN__
/* In the browser the page's own script forwards the keys (SDL's key listeners proved unreliable): scancode, down, repeat;
 * scancode 0 releases everything (the page lost focus). */
EMSCRIPTEN_KEEPALIVE void bf_web_key(int scancode, int down, int repeat) {
    if (scancode == 0) { for (int i = 0; i < 4; i++) held[i] = 0; fire_held = 0; return; }
    SDL_Event ev;
    memset(&ev, 0, sizeof ev);
    ev.type = down ? SDL_KEYDOWN : SDL_KEYUP;
    ev.key.keysym.scancode = (SDL_Scancode)scancode;
    ev.key.repeat = (Uint8)repeat;
    handle(&ev);
}
#endif

/* the program adds the damage it dealt to cell 12358 and 1 to cell 12359 for every pickup; Doom's flash rules follow */
static void update_flashes(uint8_t *tape) {
    if (bf_tape_size <= 12359) return;
    dmg_count += tape[12358] * 100; tape[12358] = 0;
    if (dmg_count > 10000) dmg_count = 10000;
    if (tape[12359]) { bonus_count += 6 * tape[12359]; tape[12359] = 0; if (bonus_count > 100) bonus_count = 100; }
    flash_red = (dmg_count / 100 + 7) / 8;
    if (flash_red > 8) flash_red = 8;
    flash_gold = flash_red ? 0 : (bonus_count + 7) / 8;
    if (flash_gold > 3) flash_gold = 3;
    dmg_count -= 58; if (dmg_count < 0) dmg_count = 0;
    if (bonus_count > 0 && (frames_total % 2)) bonus_count--;
    static int last_r, last_g;
    if (snd_log && (flash_red != last_r || flash_gold != last_g)) fprintf(stderr, "Brainfuck: flash red %d gold %d\n", flash_red, flash_gold);
    last_r = flash_red; last_g = flash_gold;
}

void bf_present(uint8_t *tape) {
    if (!win) setup();
    update_flashes(tape);
    if (bf_tape_size >= CTRL2 + 16 && tape[CTRL2] == 1) {
        if (!present_sized(tape)) { SDL_RenderClear(ren); SDL_RenderPresent(ren); }
    } else if (tape[MODE_CELL] == 1) {
        set_size(W, H);
        size_t base = (size_t)tape[OFF_CELL] * 256 + tape[OFF_CELL + 1] + tape[COL_CELL];
        for (int r = 0; r < H; r++)
            for (int c = 0; c < W; c++) {
                int idx = tape[base + (size_t)r * PITCH + c];
                if (idx > 32) idx = 32;
                for (int k = 0; k < 3; k++) rgb[(r * W + c) * 3 + k] = tape[PAL_CELL + 3 * idx + k];
            }
        SDL_UpdateTexture(tex, NULL, rgb, W * 3);
    } else {
        set_size(W, H);
        SDL_UpdateTexture(tex, NULL, tape, W * 3);
    }
    angle = tape[ANGLE_CELL] * 360.0 / 256.0;
    off_x = (int8_t)tape[X_CELL];
    off_y = (int8_t)tape[Y_CELL];
    draw();
    frames_total++; frames_sec++;
    Uint32 now = SDL_GetTicks();
    if (!sec_start) sec_start = now;
    if (now - sec_start >= 1000) {
        char title[96];
        snprintf(title, sizeof title, "Brainfuck  frame %u  %.1f fps", frames_total,
                 frames_sec * 1000.0 / (now - sec_start));
        SDL_SetWindowTitle(win, title);
        fprintf(stderr, "%s\n", title);
#ifdef __EMSCRIPTEN__
        EM_ASM({ var e = document.getElementById('fps'); if (e) e.textContent = $0.toFixed(1) + ' ticks/s'; },
               frames_sec * 1000.0 / (now - sec_start));
#endif
        frames_sec = 0; sec_start = now;
    }

    SDL_Event ev;
    while (SDL_PollEvent(&ev)) handle(&ev);
    /* title -> skill menu -> game: arrows (or W S) move the highlight, Enter / Space / F / click choose it (the program sees
     * that as the weapon key 1 to 5), the keys 1 to 5 still choose directly */
    if (menu_phase == 0) {
        if (use_req || pressed) menu_phase = 1;
    } else if (menu_phase == 1) {
        if (nav_up) menu_sel = (menu_sel + 4) % 5;
        if (nav_down) menu_sel = (menu_sel + 1) % 5;
        if (weapon_req >= 1 && weapon_req <= 5) { menu_sel = weapon_req - 1; menu_phase = 2; }
        else if (use_req || pressed) { weapon_req = menu_sel + 1; menu_phase = 2; }
        use_req = 0; pressed = 0; fire_held = 0;
    }
    nav_up = nav_down = 0;
    for (int i = 0; i < 4; i++) tape[KEY_CELL + i] = held[i];
    tape[NEW_CELL] = pressed;
    pressed = 0;
    tape[NEW_CELL + 1] = fire_held;
    tape[NEW_CELL + 2] = weapon_req;
    weapon_req = 0;
    if (bf_tape_size > 12362) { tape[12362] = map_req; }   /* the automap key (Tab), once per press */
    map_req = 0;
    tape[NEW_CELL - 1] = use_req;           /* 12295: Use (E, F, Enter, right mouse button), once per press */
    use_req = 0;
    tape[MOUSE_CELL] = (uint8_t)(int8_t)(mouse_dx > 127 ? 127 : mouse_dx < -127 ? -127 : mouse_dx);
    mouse_dx = 0;
    tape[MOUSE_CELL + 1] = (uint8_t)(int8_t)(mouse_dy > 127 ? 127 : mouse_dy < -127 ? -127 : mouse_dy);
    mouse_dy = 0;

    sound_events(tape);
    static int level_env_done;                           /* BF_LEVEL=n (0 is E1M1) starts in level n+1 */
    if (!level_env_done && n_levels > 0 && bf_tape_size > 12313) {
        level_env_done = 1;
        const char *e = getenv("BF_LEVEL");
        int k = e ? atoi(e) : -1;
        if (k > 0 && k < n_levels) {
            char name[4300];
            snprintf(name, sizeof name, "%s.L%d.lvl", data_base, k);
            load_records(tape, name);
            level_cur = k; music_play(k); tape[12313] = 1;
        }
    }
    if (bf_tape_size > 12313 && tape[12312]) {          /* the program asks for the next level */
        int kind = tape[12312];
        tape[12312] = 0;
        change_level(tape, kind);
    }

    /* testing aid: BF_POKE="frame:cell=value,cell=value;frame:..." sets tape cells (after the inputs above were written) */
    static const char *poke; static int poke_init;
    if (!poke_init) { poke = getenv("BF_POKE"); poke_init = 1; }
    for (const char *q = poke; q && *q; ) {
        long fr = strtol(q, (char **)&q, 10);
        if (*q != ':') break;
        q++;
        while (*q && *q != ';') {
            long cell = strtol(q, (char **)&q, 10);
            if (*q != '=') break;
            long val = strtol(q + 1, (char **)&q, 10);
            if ((long)frames_total == fr && cell >= 0 && (uint64_t)cell < bf_tape_size) tape[cell] = (uint8_t)val;
            if (*q == ',') q++;
        }
        if (*q == ';') q++;
    }
    /* testing aid: BF_DUMP=file BF_DUMP_FRAME=n writes the whole tape to file after frame n and exits */
    static const char *dump; static long dump_at = -2;
    if (dump_at == -2) { dump = getenv("BF_DUMP"); dump_at = getenv("BF_DUMP_FRAME") ? atol(getenv("BF_DUMP_FRAME")) : -1; }
    if (dump && (long)frames_total == dump_at) {
        FILE *f = fopen(dump, "wb");
        if (f) { fwrite(tape, 1, bf_tape_size, f); fclose(f); }
        exit(0);
    }

#ifndef __EMSCRIPTEN__
    /* Fixed 60 ticks a second whatever the machine does: wait for a deadline that moves on by 1/60 s each
     * tick (so time spent computing is not added on top). In the browser bf_c_main.c does the same. */
    static Uint64 next;
    Uint64 freq = SDL_GetPerformanceFrequency(), t = SDL_GetPerformanceCounter();
    if (!next || t > next + freq / 10) next = t;       /* first tick, or fell far behind: do not catch up */
    next += freq / BF_TICK_HZ;
    static int unpaced = -1;
    if (unpaced < 0) unpaced = getenv("BF_UNPACED") != NULL;   /* test aid: run as fast as the program computes */
    if (!unpaced && next > t) SDL_Delay((Uint32)((next - t) * 1000 / freq));
#endif
}

/* called when the program ends: keep the picture up until the window is closed */
void bf_finish(void) {
    if (!win) return;
#ifndef __EMSCRIPTEN__
    SDL_Event ev;
    while (SDL_WaitEvent(&ev)) handle(&ev);
#endif
}
