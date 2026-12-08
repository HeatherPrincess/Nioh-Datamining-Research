// Lists every instruction whose memory operand uses one of the given displacements (hex), grouped by function.
// Optional "decompile" as the last argument decompiles each function found.
//   analyzeHeadless ... -postScript FindOffsetUses.java 1698 16A0 [decompile]
// @category Nioh2
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.lang.OperandType;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.scalar.Scalar;

import java.util.*;

public class FindOffsetUses extends GhidraScript {
    @Override
    protected void run() throws Exception {
        Address base = currentProgram.getImageBase();
        Set<Long> wanted = new HashSet<>();
        boolean decompile = false;
        for (String a : getScriptArgs()) {
            if (a.equals("decompile")) decompile = true;
            else wanted.add(Long.parseLong(a, 16));
        }
        Map<Function, List<String>> hits = new LinkedHashMap<>();
        InstructionIterator it = currentProgram.getListing().getInstructions(true);
        while (it.hasNext() && !monitor.isCancelled()) {
            Instruction ins = it.next();
            for (int op = 0; op < ins.getNumOperands(); op++) {
                if ((ins.getOperandType(op) & OperandType.DYNAMIC) == 0) continue;
                for (Object o : ins.getOpObjects(op)) {
                    if (o instanceof Scalar && wanted.contains(((Scalar) o).getUnsignedValue())) {
                        Function f = getFunctionContaining(ins.getAddress());
                        hits.computeIfAbsent(f, k -> new ArrayList<>()).add(
                                Long.toHexString(ins.getAddress().subtract(base)).toUpperCase() + "  " + ins);
                    }
                }
            }
        }
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        for (Map.Entry<Function, List<String>> e : hits.entrySet()) {
            Function f = e.getKey();
            println("== " + (f == null ? "?" : f.getName() + " (RVA "
                    + Long.toHexString(f.getEntryPoint().subtract(base)).toUpperCase() + ")"));
            for (String s : e.getValue()) println("    " + s);
            if (decompile && f != null) {
                DecompileResults r = decomp.decompileFunction(f, 60, monitor);
                if (r.decompileCompleted()) println(r.getDecompiledFunction().getC());
            }
        }
    }
}
