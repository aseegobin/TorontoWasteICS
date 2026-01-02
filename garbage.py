import urllib.request
import json
import sys
import os
from datetime import datetime, timedelta
from ics import Calendar, Event, DisplayAlarm
# Get the dataset metadata by passing package_id to the package_search endpoint
# For example, to retrieve the metadata for this dataset:


'''
This function will parse through the schedules for the given year and generate a dictionary
for each schedule and the pickup days.

For example:
{
    "Tuesday1":
    {
        "2023-01-03": "Green Bin, Garbage, Christmas Tree",
        "2023-01-10": "Green Bin, Recycling",
        "2023-01-17": "Green Bin, Garbage, Christmas Tree",
        "2023-01-24": "Green Bin, Recycling",
        "2023-01-31": "Green Bin, Garbage",
        "2023-02-07": "Green Bin, Recycling",
        "2023-02-14": "Green Bin, Garbage",
        ...
    },
    "Tuesday2":
    {
        "2023-01-03": "Green Bin, Recycling",
        "2023-01-10": "Green Bin, Garbage, Christmas Tree",
        "2023-01-17": "Green Bin, Recycling",
        "2023-01-24": "Green Bin, Garbage, Christmas Tree",
        "2023-01-31": "Green Bin, Recycling",
        "2023-02-07": "Green Bin, Garbage",
        "2023-02-14": "Green Bin, Recycling",
        ...
    },
    "Wednesday1": {...},
    ...
}
'''
def proc_sched(sched):
        cal={}
        for record in sched:
                #Sometimes there are spaces in the Key Names
                item = {k.replace(' ', ''): v for k, v in record.items()}
                # Sometimes there are spaces in the calendar types.
                # These are the [Tuesday1,Tuesday2,Wednesday1...]
                cal_type = item["Calendar"].replace(" ","")
                if cal_type not in cal:
                        cal[cal_type]={}
                # For each collection schedule we want generate a dict using WeekStarting as the key
                # The value is the string representation of what will be picked up on that date
                cal[cal_type].update({ item["WeekStarting"]: gen_pickup(item) })
        return cal

# Query the Toronto Open Data API and get the garbage collection schedule for the given year.
# This will get the schedule ID for the dataset that matches 'pickup-schedule-YYYY'.
def get_id_list(year):
        url = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_show"
        params = { "id": "solid-waste-pickup-schedule"}
        response = urllib.request.urlopen(url, data=bytes(json.dumps(params), encoding="utf-8"))
        package = json.loads(response.read())
        idlist = []
        for keys in package['result']['resources']:
                # resource with url_type of `datastore` has the ID for the event data we care about
                if keys["datastore_active"] and keys["url_type"] == "datastore":
                        # the `name` key is something like: pickup-schedule-2022, so find the one that matches the year we care about
                        if year in keys["name"]:
                                idlist.append(keys["id"])
        return idlist

def get_cal(id):
        url = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/datastore_search"
        cal = list()
        total = 1
        offset = 0
        while offset < total:
                p = { "id": id,"offset": offset }
                r = urllib.request.urlopen(url, data=bytes(json.dumps(p), encoding="utf-8"))
                data = json.loads(r.read())
                if data["success"]:
                        total = data["result"]["total"]
                        for record in data["result"]["records"]:
                                cal.append(record)
                        #default ckan limit is 100
                        offset+=100
                else: 
                        break
        return cal

# Generate an ICS file to be imported
def create_ics(cal, year_folder_path):
        for cal_type in cal:
                c = Calendar()
                for date in cal[cal_type]:
                        e = Event()
                        # In 2026 they updated the timeformat to be MM/DD/YY instead of YYYY-MM-DD
                        date_obj = datetime.strptime(date,"%m/%d/%y")
                        e.begin = date_obj
                        e.name = "TOWaste - " + cal[cal_type][date]
                        e.description = "Pickup for: " + cal[cal_type][date]
                        e.transparent = True
                        e.make_all_day()

                        # trigger alert at 9pm the night before
                        # NOTE: doesn't always work with Google Calendar: https://stackoverflow.com/a/35876769
                        alarm = DisplayAlarm()
                        alarm.trigger = timedelta(hours=-int(3))

                        e.alarms = [alarm]
                        c.events.add(e)
                filename=f'{cal_type}_{date_obj.strftime("%Y")}.ics'
                print("Creating ICS for", cal_type, "Filename:", filename)
                with open(f'{year_folder_path}/{filename}', 'w') as f:
                        f.write(str(c))

# Generate the list of what is picked up on the collection date
def gen_pickup(list_val):
        list_pickup = list()
        if list_val["GreenBin"] != '0':
                list_pickup.append("Green Bin")

        # For 2026 the City of Toronto doesn't manage recycling pickup
        # so it isn't present in the dataset. We can always assume recycling
        # is alternating weeks with garbage.
        if list_val["Garbage"] != '0':
                list_pickup.append("Garbage")
        else:
                list_pickup.append("Recycling")

        if list_val["YardWaste"] != '0':
                list_pickup.append("Yard Waste")
        if list_val["ChristmasTree"] != '0':
                list_pickup.append("Christmas Tree")
        str_list = ', '.join(list_pickup)
        return str_list

def main():
        if len(sys.argv) < 2:
                print('must provide year: `python garbage.py YEAR`')
                return
        year = sys.argv[1]
        print('Generating for year:', year)
        year_folder_path = f'./{year}'
        if not os.path.exists(year_folder_path):
                os.mkdir(year_folder_path)
        cal = list()
        for id in get_id_list(year):
                cal = get_cal(id)
                sorted_cal = proc_sched(cal)
                create_ics(sorted_cal, year_folder_path)
main()
