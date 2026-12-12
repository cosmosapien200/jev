const PRODUCTS=[
 {id:1,name:'Aero Wireless Mouse',price:24.99,cat:'Accessories'},{id:2,name:'Aero Wireless Keyboard',price:49.99,cat:'Accessories'},
 {id:3,name:'Nimbus USB-C Hub',price:39.00,cat:'Accessories'},{id:4,name:'Nimbus 27" Monitor',price:229.00,cat:'Displays'},
 {id:5,name:'Pulse Noise-Cancelling Headphones',price:129.00,cat:'Audio'},{id:6,name:'Pulse Earbuds',price:59.00,cat:'Audio'},
 {id:7,name:'Orbit Laptop Stand',price:34.50,cat:'Accessories'},{id:8,name:'Orbit Webcam 1080p',price:44.00,cat:'Video'}];
function cartCount(){return (S.get().cart||[]).reduce((a,c)=>a+c.qty,0);}
function hdr(){document.body.insertAdjacentHTML('afterbegin',`<header><a href="index.html"><b>GadgetHub</b></a>
<form action="results.html" role=search style="flex:1;display:flex;gap:6px"><input name=q type=search placeholder="Search products" aria-label="Search products" style="flex:1"><button>Search</button></form>
<a href="cart.html" aria-label="Cart">Cart (${cartCount()})</a></header>`);}
