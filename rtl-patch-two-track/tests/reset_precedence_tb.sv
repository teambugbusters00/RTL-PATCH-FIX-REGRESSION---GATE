`timescale 1ns/1ps
module reset_precedence_tb;
    logic clk=0, rst_n=0;
    logic in_valid=0, in_ready, out_valid, out_ready=0;
    logic [7:0] in_data=0, out_data;
    always #5 clk=~clk;
    elastic_buffer dut(.*);

    task automatic drive(input logic reset_n, valid, input logic [7:0] data,
                         input logic ready);
        @(negedge clk);
        rst_n=reset_n; in_valid=valid; in_data=data; out_ready=ready;
        @(posedge clk);
        #1; // sample after nonblocking assignments
    endtask
    task automatic check_buffer(input logic expected_valid, input logic [7:0] expected_data,
                                input string checkpoint);
        if (out_valid !== expected_valid || (expected_valid && out_data !== expected_data))
            $fatal(1, "%s: expected valid=%b data=0x%02h; observed valid=%b data=0x%02h",
                   checkpoint, expected_valid, expected_data, out_valid, out_data);
    endtask

    string scenario;
    logic sink_ready_during_reset;
    initial begin
        if (!$value$plusargs("CASE=%s", scenario)) $fatal(1, "missing CASE");
        if (scenario == "reset_stalled") sink_ready_during_reset=0;
        else if (scenario == "reset_with_ready") sink_ready_during_reset=1;
        else $fatal(1, "unknown CASE '%s'", scenario);
        drive(1, 1, 8'h3a, 0);
        check_buffer(1, 8'h3a, "pre-reset held beat");
        // A pending new beat and either a stalled or a ready sink. Reset must
        // win at the edge: do not retain A or latch B, regardless of handshake.
        drive(0, 1, 8'hc5, sink_ready_during_reset);
        check_buffer(0, 0, "reset must flush despite active input");
        drive(1, 0, 0, 0);
        check_buffer(0, 0, "no stale beat after reset release");
        drive(1, 1, 8'h71, 0);
        check_buffer(1, 8'h71, "first post-reset beat preserved");
        drive(1, 0, 0, 1);
        check_buffer(0, 0, "first post-reset beat drained exactly once");
        $display("RESET_PRECEDENCE_PASS %s", scenario);
        $finish;
    end
endmodule
