#include <cassert>
#include <array>
#include <cstdio>
#include <vector>
#include "../unoq_firmware/cookbot_unoq/signals.h"
#include "../unoq_firmware/cookbot_unoq/display.h"

struct Recorder {
  Inputs inputs{{Reading::Clear, Reading::Clear, Reading::Clear}, Reading::Clear};
  std::vector<Outputs> log;
  Inputs read() const { return inputs; }
  void write(const Outputs &out) { log.push_back(out); }
};

static void checkSignals(const Routing &routing) {
  const Envelope test{true,{4,4,4,4},1000};
  for (int logical=0; logical<4; ++logical) {
    Controller c;
    Recorder io;
    assert(!c.request(6000,1,1,4,logical,2,1000,test));
    for (unsigned t=6000; t<=9200; t+=100) serviceSignals(c,t,io,routing);
    int highs = 0;
    for (const Outputs &sample : io.log) {
      assert(sample.enabled);
      for (int i=0; i<4; ++i) {
        assert(sample.dir[i] == (i == routing.slot[logical]));
        if (sample.step[i]) {
          ++highs;
          assert(i == routing.slot[logical]);
        }
      }
    }
    assert(highs == 1 && c.position[logical] == 1);
    if (logical < 3) io.inputs.limits[logical] = Reading::Tripped;
    else io.inputs.emergency = Reading::Tripped;
    serviceSignals(c,9300,io,routing);
    assert(!io.log.back().enabled && c.fault==(logical<3 ? Controller::LIMIT : Controller::ESTOP));
    io.inputs = Recorder{}.inputs;
    serviceSignals(c,20000,io,routing);
    assert(!io.log.back().enabled && !c.step);
  }
  for (Routing invalid : {Routing{false,{}}, Routing{true,{0,0,1,2}}, routing}) {
    Controller c;
    Recorder io;
    if (invalid.valid()) io.inputs.emergency = Reading::Unknown;
    assert(!c.request(6000,1,1,4,3,1,1000,test));
    serviceSignals(c,9000,io,invalid);
    assert(!io.log.back().enabled && !c.step && c.fault==Controller::CONFIG);
  }
  LockedIO locked;
  assert(locked.read().emergency == Reading::Unknown);
  for (auto level : locked.read().limits) assert(level == Reading::Unknown);
}

static int plateau(int period, unsigned start, bool delay) {
  Controller c;
  const Envelope test{true, {1000,1000,1000,1000}, 1000};
  int id = 1, n = 0, wrong = 0;
  std::array<unsigned,300> edge{};
  assert(!c.request(start,1,id,4,0,300,period,test));
  for (unsigned elapsed=0; elapsed<=2000000 && c.enabled; elapsed+=100) {
    unsigned now = start + elapsed;
    if (elapsed % 100000 == 0) assert(!c.request(now,1,++id,1,0,0,0,test));
    if (delay && n == 151 && now - edge[150] < 5000) continue;
    bool prev = c.step;
    c.tick(now,0,false);
    if (!prev && c.step) edge.at(n++) = now;
  }
  assert(n==300 && c.position[0]==300 && c.fault==Controller::OK && !c.enabled && !c.step);
  for (int k=100; k<200; ++k) {
    auto dt = edge[k] - edge[k-1];
    if (delay && k==151) assert(dt >= 5100);
    else if (dt != unsigned(period)) ++wrong;
  }
  std::fprintf(stderr,"T=%d, observed=%u, wrong=%d\n",period,edge[100]-edge[99],wrong);
  return wrong;
}

int main(int argc, char **argv) {
  CookDisplay d;
  assert(d.select(500,Controller::OK,false)==d.BOOT);
  assert(d.select(2000,Controller::OK,false)==d.LOST);
  assert(!d.receive(d.ARM,0,2000));
  assert(!d.receive(-1,0,2000));
  assert(!d.receive(d.RECIPE,101,2000));
  assert(d.receive(d.CUP,0,2000));
  assert(d.select(2100,Controller::OK,false)==d.CUP);
  assert(d.select(2100,Controller::OK,true)==d.ARM);
  assert(d.select(2100,Controller::ESTOP,true)==d.STOPPED);
  assert(d.select(2100,Controller::LIMIT,false)==d.FAULT);
  assert(d.select(3000,Controller::OK,false)==d.SEARCH);
  assert(d.select(4500,Controller::OK,false)==d.LOST);
  assert(d.light(d.BOOT,0)==d.AMBER);
  for (auto mode : {d.WIFI,d.CAMERA,d.LOST,d.FAULT,d.STOPPED}) {
    assert(d.light(mode,0)==d.RED && d.light(mode,500)==d.DARK);
    assert(d.light(mode,1000)==d.RED);
  }
  for (auto mode : {d.READY,d.SEARCH,d.CUP,d.RECIPE,d.PAUSE,d.ARM})
    assert(d.light(mode,0)==d.GREEN && d.light(mode,500)==d.GREEN);
  Routing routing{true,{1,0,2,3}};
  if (argc==5) for (int i=0; i<4; ++i) routing.slot[i] = argv[i+1][0]-'0';
  checkSignals(routing);
  int wrong = 0;
  for (int period : {1000,1500}) wrong += plateau(period,10000,false);
  if (wrong) return 1;
  assert(!plateau(1000,~0u-350000,true));
  assert(!plateau(1500,~0u-350000,false));
  Controller c;
  const Envelope test = {true,{4,4,4,4},1000};
  const Envelope locked = {false,{},0};
  Controller fractional;
  assert(fractional.request(6000,1,1,4,0,2,1050,test)==4);
  assert(!fractional.enabled);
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
  for (int t=284000; t<305000; t+=100) c.tick(t,0,false);
  assert(!c.enabled && !c.step && c.position[1]==3);
}
