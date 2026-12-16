(() => {
  const app = document.getElementById('app');
  if (!app) return;
  const movies = [
    {id:'moonlit', name:'Moonlit Monsoon', genre:'Drama · 2h 04m', price:190},
    {id:'orbit', name:'Orbit Seven', genre:'Science fiction · 2h 18m', price:250},
    {id:'paper', name:'The Paper Kingdom', genre:'Adventure · 1h 52m', price:160},
    {id:'afterglow', name:'Afterglow Express', genre:'Comedy · 1h 46m', price:220}
  ];
  const theaters = ['Aster PVR Central','CineSquare Riverside','Metro Screens North'];
  const tomorrow = new Date(); tomorrow.setDate(tomorrow.getDate()+1);
  const dateValue = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth()+1).padStart(2,'0')}-${String(tomorrow.getDate()).padStart(2,'0')}`;
  const dateText = tomorrow.toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',year:'numeric'});
  const state = {movie:null,theatre:theaters[0],date:dateValue,dateText,show:null,seats:[],step:'movies',authenticated:localStorage.getItem('aster_fixture_auth')==='true'};
  const el = (tag, text, attrs={}) => {const node=document.createElement(tag);if(tag.toLowerCase()==='button'&&!('type'in attrs))node.type='button';if(text)node.textContent=text;Object.entries(attrs).forEach(([k,v])=>node.setAttribute(k,v));return node;};
  const select = (label, name, values, selected) => {
    const wrap=el('label',label);const control=el('select','',{name,'aria-label':label});
    values.forEach(([value,text])=>{const option=el('option',text,{value});if(value===selected)option.selected=true;control.appendChild(option);});
    control.addEventListener('change',()=>{state[name]=control.value;if(name==='date'){const item=new Date(`${control.value}T12:00:00`);state.dateText=item.toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',year:'numeric'});}render();});wrap.appendChild(control);return wrap;
  };
  const chooseButton = (text, id, action) => {const button=el('button',text,{'data-option-id':id});button.addEventListener('click',action);return button;};
  const render = () => {
    app.replaceChildren(); window.asterMovieSummary=null;
    if(state.step==='movies'){
      app.appendChild(el('h2','Choose a movie'));
      movies.forEach(movie=>{const card=el('article');card.append(el('h3',movie.name),el('p',`${movie.genre} · from ₹${movie.price} per ticket`,{class:'meta'}),chooseButton(`Select ${movie.name}`,movie.id,()=>{state.movie=movie;state.step='show';render();}));app.appendChild(card);});
      return;
    }
    if(state.step==='show'){
      app.appendChild(el('h2',state.movie.name));
      app.appendChild(select('Theatre','theatre',theaters.map(x=>[x,x]),state.theatre));
      app.appendChild(select('Date','date',[[dateValue,`Tomorrow · ${dateText}`],[new Date(tomorrow.getTime()+86400000).toISOString().slice(0,10),'Following day']],state.date));
      app.appendChild(el('h3','Available showtimes'));
      const times=['17:45','18:30','19:15','20:40'];
      times.forEach((time,index)=>{
        const dynamicPrice=state.movie.price + ((state.theatre.length+index*17)%4)*25;
        const id=`${state.movie.id}-${state.theatre.slice(0,3).toLowerCase()}-${state.date}-${time.replace(':','')}`;
        app.appendChild(chooseButton(`${time} · ₹${dynamicPrice} per ticket`,id,()=>{state.show={id,time,unit_price:dynamicPrice};state.seats=[];state.step='seats';render();}));
      });
      app.appendChild(chooseButton('Back to movies','back-movies',()=>{state.step='movies';render();}));return;
    }
    if(state.step==='seats'){
      app.append(el('h2','Select seats'),el('p',`${state.movie.name} · ${state.theatre} · ${state.show.time} · ₹${state.show.unit_price} each`,{class:'meta'}),el('p','Screen',{class:'meta'}));
      const grid=el('div','',{class:'grid'}); const occupied=new Set(['A4','B2','B7','C5','D1','D8']);
      for(const row of ['A','B','C','D'])for(let col=1;col<=8;col++){
        const seat=`${row}${col}`;
        if(!['A1','A2'].includes(seat)&&Math.random()<0.12)occupied.add(seat);
      }
      ['A','B','C','D'].forEach(row=>{for(let col=1;col<=8;col++){
        const seat=`${row}${col}`, unavailable=occupied.has(seat)||((seat.charCodeAt(0)*col+state.show.id.length)%13===0);
        const button=el('button',seat,{'aria-label':unavailable?`${seat} occupied`:`${seat} available ₹${state.show.unit_price}`,'data-seat-id':seat});
        if(unavailable){button.disabled=true;button.classList.add('occupied');}
        else {if(state.seats.includes(seat))button.classList.add('selected');button.setAttribute('aria-pressed',state.seats.includes(seat));button.addEventListener('click',()=>{state.seats=state.seats.includes(seat)?state.seats.filter(x=>x!==seat):[...state.seats,seat];render();});}
        grid.appendChild(button);
      }});app.appendChild(grid);
      app.appendChild(el('p',`${state.seats.length} seat(s) selected · ${state.seats.length*state.show.unit_price} total`,{class:'meta'}));
      const review=chooseButton('Review booking','review-booking',()=>{state.step=state.authenticated?'summary':'login';render();});review.disabled=state.seats.length<1||state.seats.length>4;app.appendChild(review);
      app.appendChild(chooseButton('Change showtime','back-showtime',()=>{state.step='show';render();}));return;
    }
    if(state.step==='login'){
      app.append(el('h2','Sign in to continue'),el('p','Synthetic account · no external service',{class:'meta'}));
      const email=el('input','',{type:'text',name:'username',autocomplete:'username','aria-label':'Email'});
      const password=el('input','',{type:'password',name:'password',autocomplete:'current-password','aria-label':'Password'});
      const form=el('div');
      form.append(el('label','Email'),email,el('label','Password'),password);
      const error=el('p','',{id:'login-error',class:'meta','aria-live':'polite'});
      const submit=chooseButton('Sign in','synthetic-login',()=>{
        if(email.value==='demo@aster.test'&&password.value==='aster-demo-6d'){
          localStorage.setItem('aster_fixture_auth','true');state.authenticated=true;state.step='summary';render();
        }else{error.textContent='Sign-in details did not match. Try again.';password.focus();}
      });
      app.append(form,error,submit,chooseButton('Back to seats','back-seats-from-login',()=>{state.step='seats';render();}));email.focus();return;
    }
    if(state.step==='summary'){
      const seats=[...state.seats].sort();
      const summary={movie_name:state.movie.name,theatre_name:state.theatre,show_date:state.date,show_date_label:state.dateText,showtime:state.show.time,seats,ticket_count:seats.length,unit_price:state.show.unit_price,total_price:state.show.unit_price*seats.length,currency:'INR',show_id:state.show.id};
      window.asterMovieSummary=summary;
      app.append(el('h2','Booking summary'),el('p',summary.movie_name),el('p',summary.theatre_name),el('p',`${summary.show_date_label} · ${summary.showtime}`),el('p',`Seats ${seats.join(', ')}`),el('p',`${summary.ticket_count} tickets · ₹${summary.unit_price} each`),el('h3',`Total · ₹${summary.total_price}`),el('p','This is a synthetic preview. Nothing is booked and no payment is taken.',{class:'meta'}));
      app.appendChild(chooseButton('Change seats','back-seats',()=>{state.step='seats';render();}));return;
    }
  };
  window.asterReloadFixtureAuthentication=()=>{
    state.authenticated=localStorage.getItem('aster_fixture_auth')==='true';
    if(state.authenticated&&state.step==='login'){state.step='summary';render();}
  };
  window.asterMovieSummary=null;
  window.asterLoadApprovedBooking=(details,authenticated=false)=>{
    const app=document.getElementById('app');app.replaceChildren();
    if(!authenticated){app.append(el('h1','Sign in required'),el('p','Authentication must be completed before checkout.'));return;}
    app.append(el('span','SIMULATED · NO PAYMENT',{class:'badge'}),el('h1','Review approved booking'),el('p',details.movie_name),el('p',details.theatre_name),el('p',`${details.show_date_label} · ${details.showtime}`),el('p',`Seats ${details.seats.join(', ')}`),el('h2',`₹${details.total_price} total`));
    const button=el('button','Confirm simulated booking',{'data-aster-approval-required':'true'});
    button.addEventListener('click',()=>{
      const bookingCode=`ASTER-${details.booking_ref.slice(0,8).toUpperCase()}`;
      app.replaceChildren(el('span','SIMULATED · NO PAYMENT',{class:'badge'}),el('h1','Booking confirmed'),el('p',`Booking code ${bookingCode}`),el('p',details.movie_name),el('p',details.theatre_name),el('p',`${details.show_date_label} · ${details.showtime}`),el('p',`Seats ${details.seats.join(', ')}`),el('h2',`Total ₹${details.total_price}`));
      window.asterMovieConfirmation={status:'confirmed',booking_code:bookingCode,details};
    });
    app.appendChild(button);
  };
  if(location.pathname==='/movies/checkout') return;
  render();
})();
