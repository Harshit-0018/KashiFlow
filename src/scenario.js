// Deliberately illustrative. No threshold or weight is fitted to Varanasi.
const names = {god:'Godowlia', gir:'Girjaghar', mai:'Maidagin', son:'Sonarpura Road'};
const scenarios = {
  evening: {source:'das', title:'Ghat dispersal', detail:'People leave the riverfront together. Which approach merits the first check?', weights:[38,18,4,12]},
  parking: {source:'ben', title:'Parking queue', detail:'A queue forms outside Benia Bagh parking. Does it change the order of checks?', weights:[11,36,7,2]},
  restriction: {source:'mai', title:'Access change', detail:'A temporary restriction is reported near Maidagin. Watch for pressure at the perimeter.', weights:[17,14,39,5]},
  quiet: {source:null, title:'Ordinary evening', detail:'No additional report. Compare with the order during a disruption.', weights:[0,0,0,0]}
};
function ranking(key, age){
  if (!Object.hasOwn(scenarios,key) || !Number.isFinite(age) || age<0 || age>60) throw new RangeError('Check scenario and age');
  const decay = 2 ** (-age/15);
  const base = [23,29,20,18];
  return Object.keys(names).map((id,i)=>{
    const lift = scenarios[key].weights[i]*decay;
    return {id, name:names[id], base:base[i], lift, score:base[i]+lift};
  }).sort((a,b)=>b.score-a.score || a.id.localeCompare(b.id));
}
if (typeof module !== 'undefined') module.exports={scenarios,ranking};
