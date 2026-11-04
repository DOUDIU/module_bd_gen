module interface_example #(
    parameter W = 16
)(
    input logic clk, rst_n,

    input logic signed [W-1:0] request_a, request_b,
    output logic ready,

    // <right> <color=#008800>
    output wire [W-1:0] response_data,
    output response_valid,
    input response_ack,

    // <color=#D32F2F>
    inout wire [7:0] shared_bus
);
endmodule
