`timescale 1ns/1ps
module elastic_buffer(
    input  logic       clk, rst_n,
    input  logic       in_valid,
    input  logic [7:0] in_data,
    output logic       in_ready,
    output logic       out_valid,
    output logic [7:0] out_data,
    input  logic       out_ready
);
    logic full;
    logic push, pop;
    assign in_ready = !full || out_ready;
    assign out_valid = full;
    assign push = in_valid && in_ready;
    assign pop = out_valid && out_ready;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            full <= 1'b0;
            out_data <= '0;
        end else begin
            if (push) begin
                full <= 1'b1;
                out_data <= in_data;
            end
            // Bug: a pop wins even when a new item was accepted.
            if (pop) full <= 1'b0;
        end
    end
endmodule
