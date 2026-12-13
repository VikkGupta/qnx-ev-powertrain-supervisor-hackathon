#include "evg_power_limit.h"
#include <math.h>
static double value(double a,double b,double c,double x){return (a*x+b)*x+c;}
static int inside(double y,double lo,double hi){return y>=lo&&y<=hi;}
/* Monotone segment: search from right endpoint toward left; maintain a bracket
 * with one side satisfying the violated inequality. Check the other inequality
 * on the final candidate. Vertex is included as a closed endpoint. */
static int segment(double a,double b,double c,double lo,double hi,double l,double r,double *x){
    double yl=value(a,b,c,l),yr=value(a,b,c,r);int high=yr>hi;unsigned i;
    if(!isfinite(yl)||!isfinite(yr))return -1;
    if(inside(yr,lo,hi)){*x=r;return 1;}
    if((high&&yl>hi)||(!high&&yl<lo))return 0;
    if((high&&yl==hi)||(!high&&yl==lo)){*x=l;return 1;}
    for(i=0;i<64;i++){double m=l+(r-l)*.5,y=value(a,b,c,m);if(m==l||m==r)break;if(high?y<=hi:y>=lo)l=m;else r=m;}
    if(inside(value(a,b,c,l),lo,hi)){*x=l;return 1;}return 0;
}
int evg_power_scale(double a,double b,double c,double lo,double hi,double *x){
    double v=0;int rc;
    if(!x||!isfinite(a)||!isfinite(b)||!isfinite(c)||!isfinite(lo)||!isfinite(hi)||a<0||lo>hi)return -1;
    if(a>0&&b<0){v=(-b*.5)/a;v=fmin(1,v);}
    rc=segment(a,b,c,lo,hi,v,1,x);if(rc!=0||v==0)return rc;
    return segment(a,b,c,lo,hi,0,v,x);
}
