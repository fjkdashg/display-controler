# -*- coding: utf-8 -*-
# 反汇编 SensorsHid.dll 的指定符号（IAT 调用解析为名字）
import pefile, capstone, sys, re

DLL = r"C:\Windows\System32\DriverStore\FileRepository\sensorshidclassdriver.inf_amd64_60e89bbbbb8d8b9f\SensorsHid.dll"
SYMS = r"F:\WorkBuddy_Project\display-auto-rotate\tools\sensorshid_syms.txt"

pe = pefile.PE(DLL)
image_base = pe.OPTIONAL_HEADER.ImageBase
data = pe.get_memory_mapped_image()

# 载入符号表
syms = {}
for line in open(SYMS, encoding="utf-8", errors="replace"):
    m = re.match(r"0x([0-9A-Fa-f]+)\s+(.+)", line.strip())
    if m:
        syms[int(m.group(1), 16)] = m.group(2).strip()

# IAT: RVA -> 名字
iat = {}
for entry in pe.DIRECTORY_ENTRY_IMPORT:
    dllname = entry.dll.decode()
    for imp in entry.imports:
        if imp.address:
            iat[imp.address - image_base] = "%s!%s" % (dllname, imp.name.decode() if imp.name else str(imp.ordinal))

md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = False

def disasm(rva, length=0x400, out=sys.stdout):
    code = data[rva:rva+length]
    for ins in md.disasm(code, image_base + rva):
        ann = ""
        m = re.search(r"\[rip \+ (0x[0-9a-f]+)\]|\[rip - (0x[0-9a-f]+)\]", ins.op_str)
        if m:
            off = int(m.group(1) or m.group(2), 16)
            target_rva = ins.address + ins.size + (off if m.group(1) else -off)
            if target_rva in iat:
                ann = "  ; " + iat[target_rva]
            elif target_rva in syms:
                ann = "  ; " + syms[target_rva]
        # 直接 call/jmp 相对目标
        if ins.mnemonic in ("call", "jmp", "je", "jne", "jz", "jnz", "jb", "ja", "jl", "jg", "jle", "jge", "js", "jns"):
            m2 = re.match(r"0x([0-9a-f]+)", ins.op_str)
            if m2:
                tgt = int(m2.group(1), 16)
                rva_t = tgt - image_base
                if rva_t in syms:
                    ann += "  ; " + syms[rva_t]
        print("%016X  %-8s %-40s%s" % (ins.address, ins.mnemonic, ins.op_str, ann), file=out)

def sym_rva(name_sub):
    for a, n in syms.items():
        if name_sub in n and "@" in n or name_sub == n:
            return a
    return None

if __name__ == "__main__":
    targets = sys.argv[1:]
    if not targets:
        targets = ["UpdateState"]
    for t in targets:
        rva = None
        name = None
        for a, n in syms.items():
            if t in n:
                rva, name = a, n
                break
        if rva is None:
            print("symbol not found:", t); continue
        print("\n===== %s @ RVA 0x%X =====" % (name, rva))
        disasm(rva, 0x300)
