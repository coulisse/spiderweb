/* 
 * script loaded inline page in order to prepare data
 * for next operations
 * Moreover, add an event to the button of the filter form
 */
//var my_adxo_events=jQuery.parseJSON(my_adxo_events_json.replaceAll("\t",""));

var my_adxo_events = JSON.parse(my_adxo_events_json.replaceAll('\t', ''));
//var my_adxo_events = JSON.parse(my_adxo_events_json)
restore_filters(); //before the first fetch, so the table is filtered from the start
document.getElementById('form-filters').addEventListener('change', save_filters);
document.getElementById('form-filters').addEventListener('reset', () => setTimeout(delete_filters, 0));
refresh_timer(); //run first data fetch
show_sound_state();
//browsers play audio only after a user action: the first click unlocks it
document.addEventListener('pointerdown', () => { if (sound_enabled()) get_audio(); });
document.getElementById('btn-sound').addEventListener('click', toggle_sound);
document.getElementById('mode-chip').addEventListener('click', () => tb.setModeFilter(''));
document.getElementById('bodyspot').addEventListener('click', (event) => {
	const label = event.target.closest('.spot-mode');
	if (label) {
		tb.setModeFilter(tb.mode_filter === label.textContent ? '' : label.textContent);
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
	new TomSelect(document.getElementById('dxcalls'), {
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
});


