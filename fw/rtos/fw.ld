MEMORY { FLASH (rx) : ORIGIN = 0x0, LENGTH = 4M  RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 4M }
ENTRY(Reset_Handler)
__privileged_functions_region_size__ = 32K; __privileged_data_region_size__ = 32K;
__FLASH_segment_start__ = ORIGIN(FLASH); __FLASH_segment_end__ = __FLASH_segment_start__ + LENGTH(FLASH);
__SRAM_segment_start__ = ORIGIN(RAM); __SRAM_segment_end__ = __SRAM_segment_start__ + LENGTH(RAM);
__privileged_functions_start__ = ORIGIN(FLASH); __privileged_functions_end__ = __privileged_functions_start__ + __privileged_functions_region_size__;
__privileged_data_start__ = ORIGIN(RAM); __privileged_data_end__ = __privileged_data_start__ + __privileged_data_region_size__;
SECTIONS {
 .pf : { KEEP(*(.vec)) *(privileged_functions) *(.privrodata) . = ALIGN(4); FILL(0xDEAD); . = __privileged_functions_region_size__; } > FLASH
 .fsc : { . = ALIGN(4); __syscalls_flash_start__ = .; *(freertos_system_calls) . = ALIGN(4); __syscalls_flash_end__ = .; } > FLASH
 .text : { *(.text*) *(.rodata*) . = ALIGN(8); } > FLASH
 .ARM.exidx : { *(.ARM.exidx*) } > FLASH
 .pd : { _spd = .; *(privileged_data) . = ALIGN(8); _epd = .; } > RAM AT > FLASH
 _sipd = LOADADDR(.pd);
 .data __privileged_data_end__ : { _sdata = .; *(.data*) . = ALIGN(8); _edata = .; } > RAM AT > FLASH
 _sidata = LOADADDR(.data);
 .bss (NOLOAD) : { _sbss = .; *(.bss*) *(COMMON) . = ALIGN(8); _ebss = .; } > RAM
 .noinit (NOLOAD) : { *(.noinit*) . = ALIGN(8); } > RAM
 ASSERT(_epd <= __privileged_data_end__, "privileged data too large")
}
