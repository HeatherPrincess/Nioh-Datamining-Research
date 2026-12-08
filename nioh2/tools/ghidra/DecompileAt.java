// Decompiles the functions containing the given addresses and prints them.
// Arguments: one or more RVAs (hex, relative to nioh2.exe), e.g. 87BE9E 1151A8E
//   prefix an RVA with "callers:" to list the functions that call the function at that RVA.
// Run headless:
//   analyzeHeadless <projDir> <projName> -process <program> -noanalysis -readOnly
//       -scriptPath tools/ghidra -postScript DecompileAt.java 87BE9E
// @category Nioh2
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;

public class DecompileAt extends GhidraScript {
    @Override
    protected void run() throws Exception {
        Address base = currentProgram.getImageBase();
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        for (String arg : getScriptArgs()) {
            if (arg.startsWith("callers:")) {
                Address target = base.add(Long.parseLong(arg.substring(8).replace("0x", ""), 16));
                println("=================== callers of RVA " + arg.substring(8));
                for (ghidra.program.model.symbol.Reference ref : getReferencesTo(target)) {
                    Function caller = getFunctionContaining(ref.getFromAddress());
                    println("  from RVA " + Long.toHexString(ref.getFromAddress().subtract(base)).toUpperCase()
                            + " " + ref.getReferenceType() + " in "
                            + (caller == null ? "?" : caller.getName() + " (entry RVA "
                               + Long.toHexString(caller.getEntryPoint().subtract(base)).toUpperCase() + ")"));
                }
                continue;
            }
            Address addr = base.add(Long.parseLong(arg.replace("0x", ""), 16));
            Function fn = getFunctionContaining(addr);
            println("=================== RVA " + arg + " (" + addr + ")");
            if (fn == null) {
                println("no function contains this address");
                continue;
            }
            long entryRva = fn.getEntryPoint().subtract(base);
            println("function " + fn.getName() + " entry RVA " + Long.toHexString(entryRva).toUpperCase()
                    + " size " + fn.getBody().getNumAddresses() + " signature: " + fn.getSignature());
            DecompileResults res = decomp.decompileFunction(fn, 120, monitor);
            if (res.decompileCompleted()) {
                println(res.getDecompiledFunction().getC());
            } else {
                println("decompile failed: " + res.getErrorMessage());
            }
        }
        decomp.dispose();
    }
}
