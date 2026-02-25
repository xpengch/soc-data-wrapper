# NPU Core Register Map

## Overview

The NPU (Neural Processing Unit) core contains several configuration registers for controlling its operation.

## Register Definitions

### NPU_CTRL_REG

| Address | Width | Access | Reset | Description |
|---------|-------|---------|-------|-------------|
| 0x1000 | 32 | R/W | 0x00000000 | Main control register |

**Bit Fields:**
- [31:0] - Control bits for NPU operation

### NPU_STATUS_REG

| Address | Width | Access | Reset | Description |
|---------|-------|---------|-------|-------------|
| 0x1004 | 32 | RO | 0x00000000 | Status register |

**Bit Fields:**
- [31:0] - Status bits indicating NPU state

### DMA_CTRL_REG

| Address | Width | Access | Reset | Description |
|---------|-------|---------|-------|-------------|
| 0x2000 | 32 | R/W | 0x00000000 | DMA control register |

## Clock Domain

The NPU core operates in the CLK_NPU clock domain with a frequency of 1.2GHz.

## Interrupts

- IRQ_NPU_DONE: Generated when NPU processing completes
- IRQ_NPU_ERROR: Generated when NPU encounters an error

## Bus Interface

The NPU core connects to the system via the AXI bus (AXI4 interface).

## Power Domain

The NPU core is in the PD_NPU power domain with voltage 1.1V.
