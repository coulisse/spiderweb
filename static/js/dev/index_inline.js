/* 
 * script loaded inline page in order to prepare data
 * for next operations
 * Moreover, add an event to the button of the filter form
 */
//var my_adxo_events=jQuery.parseJSON(my_adxo_events_json.replaceAll("\t",""));

var my_adxo_events = JSON.parse(my_adxo_events_json.replaceAll('\t', ''));
//var my_adxo_events = JSON.parse(my_adxo_events_json)
restore_filters(); //before the first fetch, so the table is filtered from the start
build_chips();
sync_chips();
render_active();
const form_filters = document.getElementById('form-filters');
form_filters.addEventListener('change', filters_changed);
//the text filters are applied while typing, after a short pause
let text_timer = null;
form_filters.addEventListener('input', (event) => {
	if (event.target.type === 'text' && event.target.id.startsWith('comm_')) {
		clearTimeout(text_timer);
		text_timer = setTimeout(filters_changed, 500);
	}
});
form_filters.addEventListener('reset', () => setTimeout(() => {
	delete_filters();
	sync_chips();
	render_active();
	refresh_timer();
}, 0));
document.getElementById('filters-clear').addEventListener('click', () => form_filters.reset());
refresh_timer(); //run first data fetch
document.getElementById('bodyspot').addEventListener('click', (event) => {
	const label = event.target.closest('.spot-mode');
	if (label) {
		filter_by_mode(label.textContent);
	}
});
var myRefresh = setInterval(refresh_timer, timer_interval_json);
window.onload = () => {
	document.getElementById('form-filters').addEventListener('submit', mySearch);
};

document.getElementById('MyClockDisplay').addEventListener('load', showTime());

/* managing Tom Select for selecting DX callsings */
document.addEventListener('DOMContentLoaded', function () {
	var dxcallsElement = document.getElementById('dxcalls');
	const dxcalls_select = new TomSelect(document.getElementById('dxcalls'), {
		plugins: {
			remove_button: {
				title: 'Remove callsign',
			},
			'dropdown_header': {
				title: 'Callsign'
			},
			'clear_button':{
				'title':'Remove all selected options',
			}			
		},
		persist: false,
		create: true,
		createOnBlur: true,
		allowEmptyOption: true,
		maxItems: 6,
		wrap: true
	});
	//the link to close the list has no address: it is a button for the browser and for the screen readers
	const close_link = dxcalls_select.dropdown.querySelector('.dropdown-header-close');
	if (close_link) {
		close_link.setAttribute('role', 'button');
		close_link.setAttribute('aria-label', 'Close the list');
	}
});


