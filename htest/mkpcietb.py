"""pcie 的行为测试台：PIPE LTSSM 训练 (Detect -> Polling -> Config -> L0)、3DW TLP 收发与 LCRC-32 校验、MSI、IRQ_SET。"""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
out.mkdir(parents=True, exist_ok=True)
cfg = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
label = cfg.get("label", "")
k = cfg.get("knobs", {})
bsb = int(k.get("barSizeBits", 12))
role = k.get("role", "ep")
msi = bool(k.get("msi", True))
gen = k.get("gen", "gen1")
cap_val = (int(gen == "gen2") << 2) | (int(msi) << 1) | int(role == "rp")
ver_val = 0x00020000 if gen == "gen2" else 0x00010000

msi_seq = ""
if msi:
    msi_seq = '''
    // Trigger MSI write TLP
    wr(8'h04, 32'hFEE0_0000);
    wr(8'h14, 32'h0000_002A);
    wr(8'h00, 32'h0000_004D); // msi_trig=1, irq_en=1, msi_en=1, en=1
    rd(8'h28);
    while ((rv & 32'h280) != 32'h280) action
      rd(8'h28);
    endaction
    chk("msi_lcrc_ok", (rv >> 6) & 1, 1);
    rd(8'h18); chk("msi_hdr0", rv, 32'h4000_0001);
    rd(8'h20); chk("msi_hdr2", rv, 32'hFEE0_0000);
    rd(8'h24); chk("msi_data", rv, 32'h0000_002A);
    wr(8'h28, 32'h0000_0380);
    '''

txt = f'''package Pcie{label}Tb;

import StmtFSM::*;
import RegIf::*;
import Pcie::*;

(* synthesize *)
module mkPcie{label}Tb(Empty);
  PcieIfc#(8, 32, {bsb}) dut <- mkPcie(PcieCfg {{
    role: "{role}",
    msi: {str(msi).title()},
    gen: "{gen}"
  }});

  rule pipe_loop;
    dut.pipe.phy(dut.pipe.tx_data, dut.pipe.tx_datak, pack(dut.pipe.tx_elecidle == 0), dut.pipe.tx_elecidle, 1);
  endrule

  Reg#(Bit#(32)) rv  <- mkReg(0);
  Reg#(Bool)     bad <- mkReg(False);
  Reg#(Bit#(32)) cyc <- mkReg(0);

  function Action wr(Bit#(8) a, Bit#(32) v) = action
    let _ <- dut.regs.access(RegReq {{ addr: a, write: True, wdata: v, wstrb: 4'hF }});
  endaction;
  function Action rd(Bit#(8) a) = action
    let x <- dut.regs.access(RegReq {{ addr: a, write: False, wdata: 0, wstrb: 4'hF }});
    rv <= x.rdata;
  endaction;
  function Action chk(String what, Bit#(32) got, Bit#(32) want) = action
    if (got != want) begin
      $display("FAIL %s: got %08h want %08h", what, got, want);
      bad <= True;
    end
  endaction;

  Stmt test = seq
    rd(8'hF4); chk("arch_id", rv, 32'h0600_0040);
    rd(8'hF8); chk("cap", rv, 32'h{cap_val:08X});
    rd(8'hFC); chk("version", rv, 32'h{ver_val:08X});

    // Enable link + msi_en + irq_en
    wr(8'h00, 32'h0000_000D);
    rd(8'h28);
    while ((rv & 8) == 0) action
      rd(8'h28);
    endaction
    chk("link_up", (rv >> 3) & 1, 1);
    wr(8'h28, 32'h0000_0380);

    // Send 3DW MemWr TLP over PIPE
    wr(8'h08, 32'h4000_0001);
    wr(8'h0C, 32'h0100_000F);
    wr(8'h10, 32'h8000_1000);
    wr(8'h14, 32'hCAFE_BABE);
    wr(8'h00, 32'h0000_001D); // tx_send=1

    rd(8'h28);
    while ((rv & 32'h80) == 0) action
      rd(8'h28);
    endaction
    chk("rx_valid", (rv >> 5) & 1, 1);
    chk("lcrc_ok", (rv >> 6) & 1, 1);
    rd(8'h18); chk("rx_hdr0", rv, 32'h4000_0001);
    rd(8'h1C); chk("rx_hdr1", rv, 32'h0100_000F);
    rd(8'h20); chk("rx_hdr2", rv, 32'h8000_1000);
    rd(8'h24); chk("rx_data", rv, 32'hCAFE_BABE);
    wr(8'h28, 32'h0000_0380);
{msi_seq}
    // IRQ_SET test
    chk("irq low", zeroExtend(pack(dut.irq)), 0);
    wr(8'h2C, 1);
    delay(1);
    chk("irq high", zeroExtend(pack(dut.irq)), 1);
    wr(8'h28, 32'h0000_0380);
    chk("irq cleared", zeroExtend(pack(dut.irq)), 0);
  endseq;

  FSM fsm <- mkFSM(test);
  Reg#(Bool) started <- mkReg(False);

  rule go (!started);
    started <= True;
    fsm.start;
  endrule

  rule tick;
    cyc <= cyc + 1;
    if (cyc > 50000) begin
      $display("TIMEOUT");
      $finish(1);
    end
  endrule

  rule fin (started && fsm.done);
    if (bad) $display("FAILED");
    else $display("PASS pcie bsb={bsb} role={role} msi={msi} gen={gen}");
    $finish(bad ? 1 : 0);
  endrule
endmodule

endpackage
'''
(out / f"Pcie{label}Tb.bsv").write_text(txt, encoding="utf-8")
print(f"  pcie 行为测试台就位：bsb={bsb} role={role} msi={msi} gen={gen}")
