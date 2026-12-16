"""The sound effects of the game. The Brainfuck program flags an event by writing 1 into tape cell SND_CELL + id; the
runtime plays that sound and clears the cell (see bf_runtime.c). id 0 is "no sound". mksounds.py packs the lumps in
this order into NAME.snd."""
SND_CELL = 12320

SOUNDS = [None,
          ("PISTOL", "DSPISTOL"), ("SHOTGUN", "DSSHOTGN"), ("DOOROPEN", "DSDOROPN"), ("DOORCLOSE", "DSDORCLS"),
          ("SWITCH", "DSSWTCHN"), ("ITEM", "DSITEMUP"), ("WEAPON", "DSWPNUP"), ("PLAYERPAIN", "DSPLPAIN"),
          ("PLAYERDEATH", "DSPLDETH"), ("NOWAY", "DSNOWAY"),
          ("ZSIGHT", "DSPOSIT1"), ("ZPAIN", "DSPOPAIN"), ("ZDEATH", "DSPODTH1"),
          ("ISIGHT", "DSBGSIT1"), ("IATTACK", "DSCLAW"), ("IDEATH", "DSBGDTH1"),
          ("SSIGHT", "DSPOSIT2"), ("SDEATH", "DSPODTH2"),
          ("DSIGHT", "DSSGTSIT"), ("DATTACK", "DSSGTATK"), ("DPAIN", "DSDMPAIN"), ("DDEATH", "DSSGTDTH"),
          ("FIRESHOT", "DSFIRSHT"), ("FIREXPLODE", "DSFIRXPL"), ("BSIGHT", "DSBRSSIT"), ("BDEATH", "DSBRSDTH"),
          ("PUNCH", "DSPUNCH"), ("SAW", "DSSAWFUL"), ("ROCKET", "DSRLAUNC"), ("EXPLODE", "DSBAREXP")]
ID = {s[0]: i for i, s in enumerate(SOUNDS) if s}

# per monster kind (1 zombieman, 2 imp, 3 shotgunner, 4 demon): sounds when it notices you, attacks, is hurt, dies
KIND_SOUNDS = {
    "sight": [0, ID["ZSIGHT"], ID["ISIGHT"], ID["SSIGHT"], ID["DSIGHT"], 0, ID["BSIGHT"]],
    "attack": [0, ID["PISTOL"], ID["IATTACK"], ID["SHOTGUN"], ID["DATTACK"], ID["FIREXPLODE"], ID["IATTACK"]],
    "pain": [0, ID["ZPAIN"], ID["ZPAIN"], ID["ZPAIN"], ID["DPAIN"], 0, ID["DPAIN"]],
    "death": [0, ID["ZDEATH"], ID["IDEATH"], ID["SDEATH"], ID["DDEATH"], 0, ID["BDEATH"]],
}
# item effect (see mkact.py) -> sound: weapons 11, 12, 16 and 17 make the weapon pickup sound, every other item the item sound
EFFECT_SOUND = [0, ID["ITEM"], ID["ITEM"], ID["ITEM"], ID["ITEM"], ID["ITEM"], ID["ITEM"], ID["ITEM"], ID["ITEM"],
                ID["ITEM"], ID["ITEM"], ID["WEAPON"], ID["WEAPON"], ID["ITEM"], ID["ITEM"], ID["ITEM"],
                ID["WEAPON"], ID["WEAPON"], ID["ITEM"], ID["ITEM"]]
