// 64-byte CRC16/CCITT SPI mode-0 request; 16-byte CRC16 response snapshot.
// Quantized features 0..15 preserve the ESP32 floating point quantizer exactly.
module hdc_bridge(input clk, input rst, input sck, input mosi, input cs_n,
                  output miso, output idle, output fault);
 function [15:0] crcbyte;
  input [15:0] c; input [7:0] d;
  integer j; reg [15:0] v;
  begin v=c^{d,8'b0}; for(j=0;j<8;j=j+1) v=v[15]?(v<<1)^16'h1021:v<<1; crcbyte=v; end
 endfunction
 reg [2:0] ss,cc; reg [1:0] mm;
 always @(posedge clk) begin ss<={ss[1:0],sck};cc<={cc[1:0],cs_n};mm<={mm[0],mosi};end
 wire rise=ss[1]&~ss[2], fall=~ss[1]&ss[2];
 wire select=~cc[1]&cc[2], deselect=cc[1]&~cc[2];
 reg [127:0] tx;
 assign miso=cs_n?1'bz:tx[127];
 reg [7:0] rxshift; reg [2:0] bitno; reg [6:0] bytecount;
 wire [7:0] rxbyte={rxshift[6:0],mm[1]};
 reg [15:0] rxcrc,receivedcrc;
 reg [7:0] magic,cmd,ctx,nf; reg [15:0] seq;
 reg [3:0] levels[0:44]; reg badlevel,request;
 reg [7:0] error;
 reg [15:0] completed, result;
 wire core_ready,feat_ready,done;wire [15:0] score;
 reg op_valid,feat_valid,thr_we;
 reg [1:0] op; reg op_ctx;reg [5:0] nfeat;
 reg [31:0] feat_data;
 reg thr_ctx;reg [5:0] thr_feat;reg [3:0] thr_level;
 reg [3:0] state;reg [5:0] fi;
 reg [15:0] active_seq;
 reg [1:0] trained;
 reg [15:0] bundles[0:1];
 localparam INIT=0,THR_WAIT=1,IDLE=2,START=3,FEED=4,FEED_WAIT=5,WAITDONE=6;
 assign idle=(state==IDLE)&&core_ready;
 assign fault=error!=0;
 reg [127:0] response;reg [15:0] responsecrc;integer j;
 always @* begin
  response={8'h5A,8'h01,{7'b0,idle},error,completed[7:0],completed[15:8],result[7:0],result[15:8],64'b0};
  responsecrc=16'hffff;
  for(j=0;j<14;j=j+1) responsecrc=crcbyte(responsecrc,response[127-j*8-:8]);
  response[15:0]={responsecrc[7:0],responsecrc[15:8]};
 end
 always @(posedge clk) begin
  request<=0;
  if(rst) begin
   tx<=0;rxshift<=0;bitno<=0;bytecount<=0;rxcrc<=16'hffff;
   receivedcrc<=0;badlevel<=0;magic<=0;cmd<=0;ctx<=0;nf<=0;seq<=0;
  end else begin
   if(select) begin tx<=response;bitno<=0;bytecount<=0;rxcrc<=16'hffff;badlevel<=0;end
   if(!cc[1] && fall) tx<={tx[126:0],1'b0};
   if(!cc[1] && rise) begin
    rxshift<=rxbyte;bitno<=bitno+1'b1;
    if(bitno==7) begin
     if(bytecount<65) bytecount<=bytecount+1'b1;
     if(bytecount<62) rxcrc<=crcbyte(rxcrc,rxbyte);
     case(bytecount)
      0:magic<=rxbyte;1:cmd<=rxbyte;2:ctx<=rxbyte;3:nf<=rxbyte;
      4:seq[7:0]<=rxbyte;5:seq[15:8]<=rxbyte;
      62:receivedcrc[7:0]<=rxbyte;63:receivedcrc[15:8]<=rxbyte;
      default:if(bytecount>=6 && bytecount<51 && cmd!=0 && idle) begin
       levels[bytecount-6]<=rxbyte[3:0];
       if(bytecount<6+nf && rxbyte>15) badlevel<=1;
      end
     endcase
    end
   end
   if(deselect && bytecount==64 && bitno==0 && magic==8'hA5 && rxcrc==receivedcrc) request<=1;
  end
 end
 hdc_core core(.clk(clk),.rst(rst),.ready(core_ready),.op_valid(op_valid),.op(op),.op_ctx(op_ctx),
 .op_nfeat(nfeat),.feat_valid(feat_valid),.feat_ready(feat_ready),.feat_data(feat_data),
 .thr_we(thr_we),.thr_ctx(thr_ctx),.thr_feat(thr_feat),.thr_level(thr_level),
 .thr_value({28'b0,thr_level}),.done(done),.score(score));
 always @(posedge clk) begin
  op_valid<=0;feat_valid<=0;thr_we<=0;
  if(rst) begin
   state<=INIT;thr_ctx<=0;thr_feat<=0;thr_level<=1;error<=0;completed<=0;result<=0;
   trained<=0;bundles[0]<=0;bundles[1]<=0;op<=0;op_ctx<=0;nfeat<=0;fi<=0;active_seq<=0;feat_data<=0;
  end else case(state)
   INIT:if(core_ready) begin thr_we<=1;state<=THR_WAIT;end
   THR_WAIT:if(!core_ready) begin
    if(thr_level<15) thr_level<=thr_level+1'b1;
    else begin thr_level<=1;
     if(thr_feat<44) thr_feat<=thr_feat+1'b1;
     else begin thr_feat<=0;thr_ctx<=1;end
    end
    state<=(thr_ctx && thr_feat==44 && thr_level==15)?IDLE:INIT;
   end
   IDLE:if(request && cmd!=0 && seq!=completed) begin
    if(ctx>1 || cmd>4 || ((cmd==2 || cmd==4) && (nf==0 || nf>45 || badlevel)) ||
       ((cmd==3) && bundles[ctx[0]]==0) || ((cmd==4) && !trained[ctx[0]]) ||
       ((cmd==2) && bundles[ctx[0]]==16'hffff)) begin error<=1;completed<=seq;end
    else begin
     error<=0;active_seq<=seq;op<=cmd[1:0]-1'b1;op_ctx<=ctx[0];nfeat<=nf[5:0];fi<=0;
     state<=START;
    end
   end
   START:if(core_ready) begin op_valid<=1;state<=(op==1 || op==3)?FEED:WAITDONE;end
   FEED:if(feat_ready) begin feat_data<={28'b0,levels[fi]};feat_valid<=1;state<=FEED_WAIT;end
   FEED_WAIT:if(!feat_ready) begin
    fi<=fi+1'b1;state<=(fi+1==nfeat)?WAITDONE:FEED;
   end
   WAITDONE:if(done) begin
    if(op==0) begin bundles[op_ctx]<=0;trained[op_ctx]<=0;end
    if(op==1) begin bundles[op_ctx]<=bundles[op_ctx]+1'b1;trained[op_ctx]<=0;end
    if(op==2) trained[op_ctx]<=1;
    result<=op==3?score:0;completed<=active_seq;state<=IDLE;
   end
   default:state<=INIT;
  endcase
 end
endmodule
