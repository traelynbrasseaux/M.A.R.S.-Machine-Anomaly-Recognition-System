// Static continuity probe: return parity of the three ESP32 outputs.
module top(input sck, input mosi, input cs_n, output miso,
           output led_r, output led_g, output led_b);
  assign miso = sck ^ mosi ^ cs_n;
  assign led_r = ~sck;
  assign led_g = ~mosi;
  assign led_b = ~cs_n;
endmodule
