#include "fpga_hdc.h"
#include <Arduino.h>
#include <SPI.h>
#include "uplink.h"
namespace {
SPIClass bus(HSPI);
constexpr int kCs=21;
uint16_t sequence=0;
uint32_t operations=0, scores=0, failures=0, retries=0, badReplies=0;
bool available=false;
uint16_t crc(const uint8_t* data,size_t n) {
 uint16_t c=0xffff;
 while(n--) { c^=uint16_t(*data++)<<8; for(int i=0;i<8;++i)c=c&0x8000?(c<<1)^0x1021:c<<1; }
 return c;
}
bool exchange(uint8_t cmd,uint8_t ctx,const uint8_t* q,size_t n,uint16_t seq,uint8_t* reply) {
 uint8_t tx[64]={0},rx[64]={0};
 tx[0]=0xA5;tx[1]=cmd;tx[2]=ctx;tx[3]=n;tx[4]=seq;tx[5]=seq>>8;
 if(q) memcpy(tx+6,q,n);
 uint16_t c=crc(tx,62);tx[62]=c;tx[63]=c>>8;
 bus.beginTransaction(SPISettings(100000,MSBFIRST,SPI_MODE0));
 digitalWrite(kCs,LOW);delayMicroseconds(5);
 bus.transferBytes(tx,rx,cmd==0 ? 16 : sizeof tx);
 delayMicroseconds(5);digitalWrite(kCs,HIGH);bus.endTransaction();delayMicroseconds(5);
 memcpy(reply,rx,16);
 return rx[0]==0x5A && rx[1]==1 && crc(rx,14)==(uint16_t(rx[14])|(uint16_t(rx[15])<<8));
}
}
bool fpgaHdcBegin() {
 digitalWrite(kCs,HIGH);pinMode(kCs,OUTPUT);bus.begin(16,19,17,kCs);
 uint8_t r[16];uint32_t start=millis();
 do {
  if(exchange(0,0,nullptr,0,0,r)&&r[2]==1) {
   sequence=uint16_t(r[4])|(uint16_t(r[5])<<8);available=true;
   logf("fpga HDC ready: SPI 100 kHz, CS ESP21 -> UPduino32, binary hardware + software verification");return true;
  }
  delay(10);
 } while(millis()-start<1500);
 logf("fpga HDC not detected; using ESP32 software models");return false;
}
bool fpgaHdcOperation(uint8_t op,uint8_t context,const uint8_t* levels,size_t count,uint16_t& score) {
 if(!available || count>45 || context>1)return false;
 uint8_t r[16]; const uint16_t seq=++sequence;
 // A sequence is applied at most once by the FPGA; retries reuse the same sequence.
 for (unsigned attempt = 0; attempt < 3; ++attempt) {
  if (attempt) ++retries;
  if (!exchange(op,context,levels,count,seq,r)) ++badReplies;
  const uint32_t start=micros();
  do {
   delayMicroseconds(100);
   if(!exchange(0,0,nullptr,0,0,r)) {++badReplies;continue;}
   const uint16_t completed=uint16_t(r[4])|(uint16_t(r[5])<<8);
   if(r[2]==1 && completed==seq) {
    if(r[3]) {++failures;logf("fpga HDC rejected op %u, error %u",op,r[3]);return false;}
    score=uint16_t(r[6])|(uint16_t(r[7])<<8);++operations;if(op==4)++scores;
    if(score>4096){++failures;return false;}
    return true;
   }
  } while(micros()-start<40000);
 }
 ++failures;logf("fpga HDC timed out op %u seq %u, ready %u completed %u error %u",op,seq,r[2],unsigned(r[4])|(unsigned(r[5])<<8),r[3]);return false;
}

void fpgaHdcStatus() {logf("fpga HDC: %s, operations %u, scores %u, failures %u, retries %u, bad replies %u",available?"enabled":"unavailable",operations,scores,failures,retries,badReplies);}
