MEMORY { F (rx) : ORIGIN = 0x0, LENGTH = 1M  R (rwx) : ORIGIN = 0x20000000, LENGTH = 256K }
ENTRY(main)
SECTIONS { .text : { KEEP(*(.vec)) . = . + 64; *(.text*) *(.rodata*) . = ALIGN(8); } > F  .ARM.exidx : { *(.ARM.exidx*) } > F  .data : { *(.data*) . = ALIGN(8); } > R  .bss : { *(.bss*) *(COMMON) } > R }
