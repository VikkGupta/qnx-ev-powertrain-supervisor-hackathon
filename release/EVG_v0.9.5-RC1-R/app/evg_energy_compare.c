/* Offline paired experiment, NOT JEV, Guardian or a QNX scheduling test. */
#include "evg_energy.h"
#include "evg_motor_loss.h"
#include "evg_model_config.h"
#include <stdio.h>
#include <math.h>
#include <string.h>
static double demand(unsigned k){return k<1000?200:k<2000?100:k<3000?-100:0;}
int main(int argc,char **argv){
 evg_plant_t p[2];evg_energy_t e[2]={0};evg_plant_output_t o[2];const evg_loss_params_t lf=EVG_LOSS_FRONT, lr=EVG_LOSS_REAR;
 double betas[2]={.5,lr.a/(lf.a+lr.a)},err=0,workerr=0;unsigned k,j;FILE *f=stdout;
 if(argc==2){f=fopen(argv[1],"w");if(!f)return 1;}else if(argc!=1)return 1;
 fprintf(f,"step,mode,request_wheel_nm,actual_wheel_nm,vx_mps,soc,temp_c,front_nm,rear_nm,terminal_w,chemical_w,motor_loss_w,gear_loss_w,net_wh\n");
 for(j=0;j<2;j++)if(evg_plant_init_default(&p[j]))return 1;
 for(k=0;k<4000;k++){
   double s=demand(k),g=p[0].parameter[12],eta=p[0].parameter[14],wheel=s*(s>=0?g*eta:g/eta);
   for(j=0;j<2;j++){
     evg_plant_input_t u={s*betas[j],s*(1-betas[j]),0,.95,0};double *d=o[j].diagnostic;
     if(evg_energy_step(&p[j],&u,&o[j],&e[j])!=0){fprintf(stderr,"Rejected step %u mode %u\n",k,j);if(f!=stdout)fclose(f);return 1;}
     if(d[25]!=0||d[26]!=0||d[27]!=0){fprintf(stderr,"Unexpected constraint at step %u mode %u\n",k,j);if(f!=stdout)fclose(f);return 1;}
     double actual=(d[3]+d[4])*p[j].parameter[5];
     workerr=fmax(workerr,fabs(actual-wheel));
     fprintf(f,"%u,%s,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n",k,j?"analytical":"fixed",wheel,actual,o[j].state[0],o[j].state[6],o[j].state[7],d[13],d[14],d[20],d[21]*d[23],d[17]+d[18]-d[15]-d[16],d[15]+d[16]-(d[3]+d[4])*o[j].state[0],e[j].chemical_j/3600);
   }
   err=fmax(err,fabs(p[0].state[0]-p[1].state[0]));
 }
 if(f!=stdout&&fclose(f)!=0)return 1;
 fprintf(stderr,"OFFLINE synthetic comparison only; parameter SHA %s\n",EVG_CONFIG_SHA256);
 fprintf(stderr,"Steps %llu / %llu; fixed %.12g Wh; analytical %.12g Wh; speed delta %.12g m/s; wheel torque error %.12g Nm; wheel work difference %.12g J\n",(unsigned long long)e[0].steps,(unsigned long long)e[1].steps,e[0].chemical_j/3600,e[1].chemical_j/3600,err,workerr,e[0].wheel_j-e[1].wheel_j);
 return err>1e-8||workerr>1e-8||fabs(e[0].wheel_j-e[1].wheel_j)>1e-5||!(e[1].chemical_j<e[0].chemical_j);
}
