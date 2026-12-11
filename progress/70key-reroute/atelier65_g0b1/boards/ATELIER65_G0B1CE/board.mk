# The generic QMK board adds option-byte programming on startup.
# Reuse only ChibiOS GPIO/clock initialization; leave factory option bytes intact.
BOARDSRC = $(CHIBIOS)/os/hal/boards/ST_NUCLEO64_G0B1RE/board.c
BOARDINC = $(CHIBIOS)/os/hal/boards/ST_NUCLEO64_G0B1RE
ALLCSRC += $(BOARDSRC)
ALLINC += $(BOARDINC)
