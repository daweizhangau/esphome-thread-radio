"""Runs the patched function on a simulated Cortex-M4.

Downloads Koenkk's 2025.3.1 release (about 80 KB). Set RCP_HEX to use a file you already have.
"""

import io
import os
import struct

import capstone
import patch_rcp
import pytest
import unicorn
from intelhex import IntelHex
from unicorn import arm_const as arm

FLASH_SIZE = 0x58000
FUNCTION = 0x36E0            # otPlatRadioClearSrcMatchExtEntry()
UPDATE_RADIO = 0x28B0        # rfCoreModifySourceMatchEntry(), replaced by the test
TABLE_POINTER = 0x3744       # holds the address of the source match table
RETURN_TO = 0x57000
STACK = 0x2001FF00
ADDRESS_AT = 0x20010008
SLOTS = 10
ALL_USED = (1 << SLOTS) - 1
CHILD = bytes.fromhex("1122334455667788")
SAVED = [arm.UC_ARM_REG_R4, arm.UC_ARM_REG_R5, arm.UC_ARM_REG_R6,
         arm.UC_ARM_REG_R7, arm.UC_ARM_REG_R8, arm.UC_ARM_REG_R9]


@pytest.fixture(scope="module")
def original():
    path = os.environ.get("RCP_HEX")
    return IntelHex(path if path else io.StringIO(patch_rcp.download()))


@pytest.fixture(scope="module")
def patched(original):
    image = IntelHex(original)
    patch_rcp.patch(image)
    return image


def flash(image):
    copy = IntelHex(image)
    copy.padding = 0xFF
    return bytes(copy.tobinarray(start=0, size=FLASH_SIZE))


def remove_child(image, slot, child=CHILD, offset=0, receiving=True):
    """Call the function with CHILD stored in slot. Returns what it did."""
    code = flash(image)
    table = struct.unpack_from("<I", code, TABLE_POINTER)[0]
    disassembler = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    result = {"fault": False, "slot": None}

    cpu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
    cpu.mem_map(0, FLASH_SIZE)
    cpu.mem_write(0, code)
    cpu.mem_map(0x20000000, 0x20000)
    # The radio stores addresses with their bytes reversed.
    entries = b"".join(CHILD[::-1] if i == slot else bytes([i + 1] * 8) for i in range(SLOTS))
    cpu.mem_write(table, struct.pack("<II", ALL_USED, ALL_USED) + entries)
    cpu.mem_write(ADDRESS_AT + offset, child)

    def on_instruction(cpu, address, size, _):
        if address == UPDATE_RADIO:
            result["slot"] = cpu.reg_read(arm.UC_ARM_REG_R1)
            cpu.reg_write(arm.UC_ARM_REG_R0, 0x81 if receiving else 0x01)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
            return
        # The simulator allows an unaligned LDRD, but the real chip faults.
        instruction = next(disassembler.disasm(code[address:address + 4], address))
        if (instruction.mnemonic.startswith("ldrd") and "[r1]" in instruction.op_str
                and cpu.reg_read(arm.UC_ARM_REG_R1) % 4):
            result["fault"] = True
            cpu.emu_stop()

    cpu.hook_add(unicorn.UC_HOOK_CODE, on_instruction)
    cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
    cpu.reg_write(arm.UC_ARM_REG_R1, ADDRESS_AT + offset)
    cpu.reg_write(arm.UC_ARM_REG_LR, RETURN_TO | 1)
    for i, register in enumerate(SAVED):
        cpu.reg_write(register, 0xA0 + i)
    cpu.emu_start(FUNCTION | 1, RETURN_TO, count=5000)

    result["error"] = cpu.reg_read(arm.UC_ARM_REG_R0)
    result["used"] = struct.unpack("<II", cpu.mem_read(table, 8))
    result["registers kept"] = (cpu.reg_read(arm.UC_ARM_REG_SP) == STACK and
                                all(cpu.reg_read(r) == 0xA0 + i for i, r in enumerate(SAVED)))
    return result


def test_only_the_44_bytes_change(original, patched):
    before, after = flash(original), flash(patched)
    changed = [i for i in range(FLASH_SIZE) if before[i] != after[i]]
    assert patch_rcp.START <= changed[0] and changed[-1] < patch_rcp.START + 44
    assert original.segments() == patched.segments()


def test_refuses_to_patch_twice(patched):
    with pytest.raises(SystemExit, match="already patched"):
        patch_rcp.patch(IntelHex(patched))


def test_the_original_faults_on_an_unaligned_address(original):
    assert remove_child(original, slot=3, offset=2)["fault"]


def test_the_original_cannot_find_the_child(original):
    result = remove_child(original, slot=3)
    assert not result["fault"]
    assert result["error"] != 0 and result["slot"] is None


@pytest.mark.parametrize("offset", range(4))
@pytest.mark.parametrize("receiving", [True, False])
def test_the_patch_removes_the_right_child(patched, offset, receiving):
    for slot in range(SLOTS):
        result = remove_child(patched, slot, offset=offset, receiving=receiving)
        # While receiving, the radio core updates the table itself.
        used = ALL_USED if receiving else ALL_USED & ~(1 << slot)
        assert result == {"fault": False, "slot": slot, "error": 0,
                          "used": (used, used), "registers kept": True}


def test_the_patch_reports_an_unknown_child(patched):
    result = remove_child(patched, slot=3, child=b"\xee" * 8)
    assert result["error"] == 10  # OT_ERROR_NO_ADDRESS
    assert result["slot"] is None and result["used"] == (ALL_USED, ALL_USED)
