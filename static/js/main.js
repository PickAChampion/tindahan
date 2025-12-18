document.addEventListener('DOMContentLoaded', function(){
	console.log('Tindahan ni Galve — homepage loaded');
	var navToggle = document.getElementById('nav-toggle');
	var navList = document.querySelector('.nav-list');
	if(navToggle && navList){
		navToggle.addEventListener('click', function(){
			navList.classList.toggle('show');
		});
	}
});
