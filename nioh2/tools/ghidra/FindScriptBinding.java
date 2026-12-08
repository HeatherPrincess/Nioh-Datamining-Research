// For each script-API name given (e.g. "Shot::GetItemID"), finds where the name string is referenced
// (the binding registration), prints the instructions around each reference, and decompiles every
// function whose address is loaded nearby (the bound C++ implementation).
// Run headless:
//   analyzeHeadless D:\ClaudeAiResources\GhidraProjects\Nioh2 Nioh2_1.28.8.0 -process nioh2_1.28.8.0_decrypted.exe
//       -noanalysis -readOnly -scriptPath tools/ghidra -postScript FindScriptBinding.java "Shot::GetItemID"
// @category Nioh2
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.symbol.Reference;

import java.util.LinkedHashSet;
import java.util.Set;

public class FindScriptBinding extends GhidraScript {
    @Override
    protected void run() throws Exception {
        Address base = currentProgram.getImageBase();
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        for (String name : getScriptArgs()) {
            byte[] needle = (name + "\0").getBytes("US-ASCII");
            Address s = currentProgram.getMemory().findBytes(currentProgram.getMinAddress(), needle, null, true, monitor);
            println("################ " + name + " string at " + (s == null ? "NOT FOUND" : "RVA " + rva(s, base)));
            if (s == null) continue;
            Set<Function> impls = new LinkedHashSet<>();
            for (Reference ref : getReferencesTo(s)) {
                Address from = ref.getFromAddress();
                Function f = getFunctionContaining(from);
                println("  ref from RVA " + rva(from, base) + " in " + (f == null ? "?" : f.getName()));
                Instruction ins = getInstructionAt(from);
                if (ins == null) { println("    (data reference)"); continue; }
                for (int i = 0; i < 4 && ins.getPrevious() != null; i++) ins = ins.getPrevious();
                for (int i = 0; i < 12 && ins != null; i++, ins = ins.getNext()) {
                    println("    " + rva(ins.getAddress(), base) + "  " + ins);
                    for (Reference r : ins.getReferencesFrom()) {
                        Function g = getFunctionAt(r.getToAddress());
                        if (g != null && !g.equals(f) && ins.getMnemonicString().startsWith("LEA")) impls.add(g);
                    }
                }
            }
            for (Function g : impls) {
                println("  ===== decompiled " + g.getName() + " (RVA " + rva(g.getEntryPoint(), base) + ")");
                DecompileResults res = decomp.decompileFunction(g, 60, monitor);
                println(res.decompileCompleted() ? res.getDecompiledFunction().getC() : "  decompile failed");
            }
        }
    }

    private static String rva(Address a, Address base) {
        return Long.toHexString(a.subtract(base)).toUpperCase();
    }
}
