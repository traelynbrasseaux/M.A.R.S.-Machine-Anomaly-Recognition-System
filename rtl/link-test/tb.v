module tb;
reg sck=0, mosi=0, cs_n=0;
wire miso;
top dut(sck,mosi,cs_n,miso,,,);
reg [7:0] got, value, expected;
integer t,n,b;
initial begin
 #10; cs_n=1; #10;
 for(t=0;t<64;t=t+1) begin
  cs_n=0; expected=8'hA5;
  for(n=0;n<33;n=n+1) begin
   value=t*37+n*73; got=0;
   for(b=7;b>=0;b=b-1) begin
    mosi=value[b]; #25; sck=1; #25; got={got[6:0],miso}; sck=0; #1;
   end
   if(got !== expected) $fatal(1,"t=%0d n=%0d got=%h expected=%h",t,n,got,expected);
   expected=value^8'h5A;
  end
  cs_n=1; #50;
 end
 $display("PASS: 2112 bytes and 64 CS resets"); $finish;
end
endmodule
