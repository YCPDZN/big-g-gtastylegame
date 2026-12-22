using UnityEngine;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace BigG
{
    /// <summary>Takes down how things stand in the city for a save, and puts them back when it is loaded.</summary>
    public static class GameState
    {
        public static SaveData Capture()
        {
            City city = City.Instance;
            PlayerController player = city.Player;
            VehicleController car = player.Vehicle;
            var weather = Object.FindAnyObjectByType<Weather>();
            var camera = Object.FindAnyObjectByType<ThirdPersonCamera>();
            Vector3 at = car ? car.transform.position : player.Footing;
            var data = new SaveData
            {
                scene = SceneManager.GetActiveScene().name,
                place = city.Data.StreetAt(at) ?? city.Data.DistrictAt(at),
                hour = DayNight.Hour,
                position = at,
                heading = (car ? car.transform : player.transform).eulerAngles.y,
                driving = car
            };
            if (camera) (data.lookYaw, data.lookPitch) = (camera.Yaw, camera.Pitch);
            if (weather) weather.Save(data);
            if (car) data.car = new SaveData.CarData { model = car.name, paint = car.Paint, position = at, heading = data.heading };
            if (CitizenCrowd.Instance) data.society = CitizenCrowd.Instance.Society;
            return data;
        }

        /// <summary>Called by City as it starts, before anything has moved.</summary>
        public static void Restore(City city, SaveData data)
        {
            PlayerController player = city.Player;
            var time = Object.FindAnyObjectByType<DayNight>();
            var weather = Object.FindAnyObjectByType<Weather>();
            var camera = Object.FindAnyObjectByType<ThirdPersonCamera>();
            var traffic = Object.FindAnyObjectByType<TrafficSystem>();
            if (time) time.SetHour(data.hour);
            if (weather) weather.Load(data);
            player.Place(data.position, data.heading);
            if (data.driving && traffic)
            {
                VehicleController car = traffic.Bring(data.car.model, data.car.paint, data.car.position + Vector3.up * 0.4f, Quaternion.Euler(0f, data.car.heading, 0f));
                if (car) player.GetIn(car);
            }
            if (camera) camera.Look(data.lookYaw, data.lookPitch);
        }

        /// <summary>The scene to open for a save, with the save lined up for it.</summary>
        public static string Prepare(SaveData data, string otherwise)
        {
            SaveGame.Loading = data;
            return Application.CanStreamedLevelBeLoaded(data.scene) ? data.scene : otherwise;
        }
    }
}
