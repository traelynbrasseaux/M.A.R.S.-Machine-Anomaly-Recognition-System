// Wiring diagnostic only: mode-0 SPI, MSB first.
// First reply after CS assertion is A5; subsequent replies are previous RX XOR 5A.
module top(input sck, input mosi, input cs_n, output miso,
           output led_r, output led_g, output led_b);
  reg [7:0] rx;
  reg [2:0] bits;
  reg [7:0] tx;
  always @(posedge sck or posedge cs_n)
    if (cs_n) begin rx <= 0; bits <= 0; end
    else begin rx <= {rx[6:0], mosi}; bits <= bits + 1'b1; end
  always @(negedge sck or posedge cs_n)
    if (cs_n) tx <= 8'hA5;
    else if (bits == 0) tx <= rx ^ 8'h5A;
    else tx <= {tx[6:0], 1'b0};
  assign miso = cs_n ? 1'bz : tx[7];
  assign led_r = 1'b1;
  assign led_g = 1'b0;
  assign led_b = 1'b1;
endmodule
