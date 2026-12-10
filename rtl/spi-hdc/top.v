module top(input sck,input mosi,input cs_n,output miso,output led_r,output led_g,output led_b);
 wire clk,idle,fault;
 SB_HFOSC #(.CLKHF_DIV("0b01")) osc(.CLKHFPU(1'b1),.CLKHFEN(1'b1),.CLKHF(clk));
 reg [3:0] por=0;
 always @(posedge clk) if(~&por) por<=por+1'b1;
 hdc_bridge bridge(.clk(clk),.rst(~&por),.sck(sck),.mosi(mosi),.cs_n(cs_n),.miso(miso),.idle(idle),.fault(fault));
 SB_RGBA_DRV #(.CURRENT_MODE("0b1"),.RGB0_CURRENT("0b000001"),.RGB1_CURRENT("0b000001"),.RGB2_CURRENT("0b000001"))
 rgb(.CURREN(1'b1),.RGBLEDEN(1'b1),.RGB0PWM(idle&&!fault),.RGB1PWM(!idle),.RGB2PWM(fault),.RGB0(led_g),.RGB1(led_b),.RGB2(led_r));
endmodule
