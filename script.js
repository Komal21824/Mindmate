function saveMood(mood){

fetch("/save_mood",{
method:"POST",
headers:{
"Content-Type":"application/json"
},
body:JSON.stringify({mood:mood})
})

.then(r=>r.json())

.then(data=>{
document.getElementById("result").innerHTML="Mood Saved"
})

}

function analyzeMood(){

let text=document.getElementById("journalText").value

fetch("/analyze",{
method:"POST",
headers:{
"Content-Type":"application/json"
},
body:JSON.stringify({text:text})
})

.then(r=>r.json())

.then(data=>{
document.getElementById("sentiment").innerHTML=data.sentiment
})

}

function getQuote(){

fetch("/quote")

.then(r=>r.json())

.then(data=>{
document.getElementById("quote").innerHTML=data.quote
})

}

document.addEventListener('DOMContentLoaded', function() {
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebarOverlay = document.getElementById('sidebarOverlay');
    const body = document.body;

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function() {
            body.classList.toggle('sidebar-open');
        });
    }

    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', function() {
            body.classList.remove('sidebar-open');
        });
    }

    // Close sidebar when clicking a nav link on mobile
    const navLinks = document.querySelectorAll('.sidebar-nav a');
    navLinks.forEach(link => {
        link.addEventListener('click', () => {
            if (window.innerWidth <= 768) {
                body.classList.remove('sidebar-open');
            }
        });
    });
});
