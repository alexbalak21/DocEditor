function o(e){const t=Math.round((Number(e)+Number.EPSILON)*100)/100,[r,n]=Math.abs(t).toFixed(2).split(".");return(t<0?"-":"")+r.replace(/\B(?=(\d{3})+(?!\d))/g," ")+"."+n}export{o as f};
