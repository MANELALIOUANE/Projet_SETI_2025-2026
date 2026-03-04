# LETS RISC-V Memoryless Compilation Pipeline (SETI)

Ce dépôt contient une chaîne de compilation qui transforme du C compilé par LLVM en **assembleur compatible avec une architecture “memoryless”** (sans stack, sans mémoire globale) en remplaçant les accès mémoire par des **registres virtuels**.

---



## Objectif

Architecture cible :
- Pas de stack (pas de `sp`, pas de frame)
- Pas de mémoire globale pour l’état (pas de `lw/sw` )
- Uniquement des registres (dont des registres virtuels `R0..R255`)

Objectif final :
- variables locales (stack slots) → registres virtuels `R32+`
- variables persistantes globales (état) → registres virtuels `R200+`
- appels de fonctions sans sauvegarde/restauration via stack

---

## Pipeline (flow)

C source
↓ clang
LLVM IR (.ll)
↓ llc
RISC-V ASM (.s)
↓ lets_stack_elim.py (stack slots -XX(s0) → R32+)
↓ lets_asm_clean.py (supprime directives debug inutiles)
↓ lets_state_detect.py (détecte l’état global dans LLVM IR)
↓ lets_state_elim.py (globals %lo(x*) → registres R200+)
↓ FINAL ASM (.final.s)


## Structure du dépôt
├── Makefile
├── README.md
├── .gitignore
├── src/
│ ├── Convolution.c
│ ├── test_stack.c
│ └── calls_demo.c
└── tools/
├── lets_stack_elim.py
├── lets_asm_clean.py
├── lets_state_detect.py
├── lets_state_elim.py
├── lets_callsave_elim.py
└── lets_manifest.py


---

## Prérequis

- clang / LLVM (clang, llc, opt)
- Python 3
- RISC-V sysroot/toolchain accessible 



## Commandes principales

### Nettoyage
make clean

### test 
make clean
make CFILE=Convolution.c lets
make test

