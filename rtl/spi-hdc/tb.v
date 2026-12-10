`timescale 1ns/1ps
module tb;
reg clk=0;always #20 clk=~clk;
reg rst=1,sck=0,mosi=0,cs_n=1;wire miso,idle,fault;
hdc_bridge dut(clk,rst,sck,mosi,cs_n,miso,idle,fault);
reg [7:0] vectors[0:1407];reg [15:0] expected[0:21];
reg [7:0] packet[0:63];reg [7:0] reply[0:63];
integer i,b,t,attempt;reg[15:0] c;reg[15:0] seq;reg finished;
function [15:0] crcbyte;
 input [15:0] x;input [7:0] d;integer k;reg[15:0] v;
 begin v=x^{d,8'b0};for(k=0;k<8;k=k+1)v=v[15]?(v<<1)^16'h1021:v<<1;crcbyte=v;end
endfunction
task transfer;
 input integer length;
 begin
 cs_n=0;#1000;
 for(i=0;i<length;i=i+1)begin
 reply[i]=0;
 for(b=7;b>=0;b=b-1)begin mosi=packet[i][b];#1000;sck=1;#1000;reply[i]={reply[i][6:0],miso};sck=0;end
 end
 #1000;cs_n=1;#1000;
 c=16'hffff;for(i=0;i<14;i=i+1)c=crcbyte(c,reply[i]);
 if(reply[0]!==8'h5A || c!=={reply[15],reply[14]})$fatal(1,"bad response CRC or identity");
 end
endtask
task poll;
 begin
 for(i=0;i<64;i=i+1)packet[i]=0;packet[0]=8'hA5;
 c=16'hffff;for(i=0;i<62;i=i+1)c=crcbyte(c,packet[i]);packet[62]=c[7:0];packet[63]=c[15:8];transfer(16);
 end
endtask
initial begin
 $readmemh("logs/spi-hdc-vectors.hex",vectors);$readmemh("logs/spi-hdc-expected.hex",expected);
 #200;rst=0;wait(idle);#1000;
 // Corrupted requests must not mutate completion or models.
 poll;packet[1]=1;packet[4]=99;transfer(64);poll;
 if({reply[5],reply[4]}!==0)$fatal(1,"corrupt request accepted");
 for(t=0;t<22;t=t+1)begin
 for(i=0;i<64;i=i+1)packet[i]=vectors[t*64+i];seq=t+1;
 transfer(64);finished=0;
 for(attempt=0;attempt<20 && !finished;attempt=attempt+1)begin
 poll;finished=(reply[2]==1 && {reply[5],reply[4]}==seq);
 end
 if(!finished || reply[3]!=0 || {reply[7],reply[6]}!==expected[t])
 $fatal(1,"operation %0d failed: done=%d error=%d score=%d expected=%d state=%d",t,finished,reply[3],{reply[7],reply[6]},expected[t],dut.state);
 // Re-sending the same completed sequence must never bundle a window twice.
 for(i=0;i<64;i=i+1)packet[i]=vectors[t*64+i];
 transfer(64);poll;
 if(reply[2]!=1 || {reply[5],reply[4]}!=seq || {reply[7],reply[6]}!==expected[t])
 $fatal(1,"duplicate sequence changed completion");
 $display("PASS op %0d score %0d",t,{reply[7],reply[6]});
 end
 $display("PASS SPI HDC: CRC rejection, dual contexts, exact scores, context clear isolation");$finish;
end
initial begin #200000000;$fatal(1,"simulation timeout");end
endmodule
