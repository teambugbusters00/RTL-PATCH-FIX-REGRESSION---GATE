`timescale 1ns/1ps
module buffer_tb;
    logic clk=0, rst_n=0;
    logic in_valid=0, in_ready, out_valid, out_ready=0;
    logic [7:0] in_data=0, out_data;
    always #5 clk=~clk;
    elastic_buffer dut(.*);

    task automatic drive(input logic in_v, input logic [7:0] data, input logic out_r);
        @(negedge clk);
        in_valid=in_v; in_data=data; out_ready=out_r;
        #1;
    endtask
    task automatic expect_buffer(input logic valid, input logic [7:0] data, input string context_msg);
        if (out_valid !== valid)
            $fatal(1, "%s: out_valid expected %0b, observed %0b", context_msg, valid, out_valid);
        if (valid && out_data !== data)
            $fatal(1, "%s: out_data expected 0x%02h, observed 0x%02h", context_msg, data, out_data);
    endtask
    task automatic expect_ready(input logic ready, input string context_msg);
        if (in_ready !== ready)
            $fatal(1, "%s: in_ready expected %0b, observed %0b", context_msg, ready, in_ready);
    endtask

    task automatic trace_state(input string label);
        $display("PATCH_GATE_TRACE %0d %s %0b %02h %0b %0b %02h %0b",
            $time, label, in_valid, in_data, in_ready, out_valid, out_data, out_ready);
    endtask

    string case_name;
    logic model_full;
    logic [7:0] model_data, pending_data, next_data;
    logic pending_valid, next_valid, sink_ready, handshake, model_ready;
    integer cycle, seed;
    logic [31:0] prng;
    function automatic logic [31:0] advance(input logic [31:0] value);
        logic [31:0] x;
        begin
            x=value^(value<<13);
            x=x^(x>>17);
            advance=x^(x<<5);
        end
    endfunction

    initial begin
        if (!$value$plusargs("CASE=%s", case_name)) $fatal(1, "Missing test case");
        if (!$value$plusargs("SEED=%d", seed)) seed=17;
        repeat (2) @(negedge clk);
        rst_n=1;
        if (case_name=="rollover") begin
            drive(1, 8'h3a, 0);
            expect_ready(1, "empty slot accepts A");
            drive(1, 8'hc5, 1);
            trace_state("before_rollover");
            expect_ready(1, "pop frees slot for B on the same edge");
            expect_buffer(1, 8'h3a, "A is the outgoing beat");
            drive(0, 0, 0);
            trace_state("after_rollover");
            expect_buffer(1, 8'hc5, "B must remain buffered after simultaneous pop/push");
        end else if (case_name=="hold") begin
            drive(1, 8'h3a, 0);
            drive(1, 8'hc5, 0);
            trace_state("before_stall_edge");
            expect_ready(0, "producer must wait while the buffer is full and stalled");
            expect_buffer(1, 8'h3a, "A is held before stall edge");
            // Producer obeys ready/valid and keeps B stable while blocked.
            drive(1, 8'hc5, 0);
            trace_state("after_stall_edge");
            expect_ready(0, "producer remains blocked");
            expect_buffer(1, 8'h3a, "A must not be overwritten by unaccepted B");
        end else if (case_name=="ordered_drain") begin
            drive(1, 8'h01, 0);
            drive(0, 0, 1);
            expect_buffer(1, 8'h01, "consume first beat");
            drive(1, 8'h02, 0);
            expect_buffer(0, 0, "empty after first consume");
            drive(0, 0, 1);
            expect_buffer(1, 8'h02, "consume second beat");
            drive(0, 0, 1);
            expect_buffer(0, 0, "no duplicate after drain");
        end else if (case_name=="reset_flush") begin
            drive(1, 8'h99, 0);
            drive(0, 0, 0);
            expect_buffer(1, 8'h99, "slot occupied before reset");
            rst_n=0;
            drive(0, 0, 0);
            expect_buffer(0, 0, "reset discards old beat");
            expect_ready(1, "reset leaves empty buffer ready");
        end else if (case_name=="scoreboard") begin
            model_full=0; model_data=0; pending_valid=0; pending_data=0;
            prng=(seed==0)?32'h1:seed;
            for (cycle=0; cycle<256; cycle=cycle+1) begin
                prng=advance(prng);
                sink_ready=prng[6] || prng[11];
                next_valid=pending_valid || prng[1] || prng[9];
                next_data=pending_valid ? pending_data : prng[23:16];
                drive(next_valid, next_data, sink_ready);
                model_ready=!model_full || sink_ready;
                expect_ready(model_ready, $sformatf("seed %0d cycle %0d", seed, cycle));
                expect_buffer(model_full, model_data, $sformatf("seed %0d cycle %0d", seed, cycle));
                handshake=next_valid && model_ready;
                if (handshake) begin
                    model_full=1; model_data=next_data;
                end else if (model_full && sink_ready) model_full=0;
                pending_valid=next_valid && !handshake;
                pending_data=next_data;
            end
            drive(pending_valid, pending_data, 1);
            expect_buffer(model_full, model_data, "256-cycle schedule terminal state");
        end else $fatal(1, "Unknown case: %s", case_name);
        $display("PATCH_GATE_PASS %s", case_name);
        $finish;
    end
endmodule
