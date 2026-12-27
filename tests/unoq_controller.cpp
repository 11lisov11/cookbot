#include <cassert>
#include "../unoq_firmware/cookbot_unoq/controller.h"

int main() {
  Controller c;
  const Envelope test = {true,{4,4,4,4},1000};
  const Envelope locked = {false,{},0};
  assert(!c.enabled && !c.step);
  assert(c.request(6000,2,1,4,0,2,1000,test)==1);
  assert(c.request(6000,1,1,4,0,2,1000,locked)==4);
  assert(c.request(7000,1,2,3,0,0,0,test)==0);
  assert(c.request(8000,1,3,4,0,2,1000,test)==0);
  assert(c.request(8000,1,3,4,0,2,1000,test)==2);
  assert(c.enabled && !c.step);
  c.tick(11000,0,false);
  assert(c.step && c.position[0]==1);
  c.tick(11005,0,false);
  assert(!c.step);
  c.tick(11006,4,false);
  assert(!c.enabled && c.fault==Controller::LIMIT);
  assert(c.request(12000,1,4,3,0,0,0,test)==3);
  c.tick(18000,0,false);
  c.tick(24000,0,false);
  assert(!c.enabled);
  assert(!c.request(24000,1,5,3,0,0,0,test));
  assert(!c.request(25000,1,6,4,3,2,1500,test));
  c.tick(275000,0,false);
  assert(!c.enabled && c.fault==Controller::LINK);
  assert(!c.request(276000,1,7,1,0,0,0,test));
  assert(c.request(277000,1,8,4,3,1,1000,test)==3);
  assert(!c.request(278000,1,9,3,0,0,0,test));
  assert(!c.request(279000,1,10,4,1,2,1500,test));
  c.tick(280000,0,true);
  assert(!c.enabled && c.fault==Controller::ESTOP);
  assert(!c.request(281000,1,11,3,0,0,0,test));
  assert(c.request(282000,1,12,4,1,5,1000,test)==4);
  assert(!c.request(283000,1,13,3,0,0,0,test));
  assert(!c.request(284000,1,14,4,1,3,1000,test));
  for (int t=284000; t<305000; ++t) c.tick(t,0,false);
  assert(!c.enabled && !c.step && c.position[1]==3);
}
